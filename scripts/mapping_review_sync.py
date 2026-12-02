"""Synchronize Stage 2 review decisions without importing changes to generated text."""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import posixpath
import zipfile
from collections.abc import Iterable, Mapping
from copy import deepcopy
from io import BytesIO
from xml.etree import ElementTree
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from xml.sax.saxutils import escape, quoteattr

from openpyxl import load_workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import PatternFill
from openpyxl.styles import Protection, Alignment
from openpyxl.utils import get_column_letter, column_index_from_string
from openpyxl.utils.cell import coordinate_from_string
from openpyxl.utils.exceptions import IllegalCharacterError, InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.cell_range import MultiCellRange
from openpyxl.xml.functions import tostring
from requirement_allocation_policy import requires_hierarchy_parent
from approved_snapshot_resolver import validate_governed_source_context, validate_governed_source_review
from governed_descriptive_scope import (
    CLASSIFICATION_FIELD, DESCRIPTIVE_REVIEW_FIELDS, DESCRIPTIVE_SCOPE_FIELDS,
    DESCRIPTIVE_SCOPES, DESTINATION_FIELDS, DOCUMENT_ROLES,
    descriptive_block_choices, review_classification, serialize_descriptive_destinations,
)
from descriptive_review_proposals import (
    LEVEL_CHOICES, PROPOSAL_FIELDS, VISIBLE_DESCRIPTIVE_FIELDS, VISIBLE_PROPOSAL_FIELDS,
    accepted_destination_rows, legacy_destination_rows, refresh_destination_proposals,
)


DESCRIPTIVE_SHEET = "Descriptive Content Review"
DESTINATIONS_SHEET = "Shared Evidence Destinations"
ARCHITECTURE_SHEET = "Architecture Mapping Review"
FIGURE_REVIEW_SHEET = "Figure Requirements Review"
DESCRIPTIVE_DROPDOWN_CHOICES = {
    "review_decision": ("pending", "approved", "rejected"),
    "domain": ("digital", "analog", "mixed_signal", "system"),
    CLASSIFICATION_FIELD: DESCRIPTIVE_SCOPES,
}


def _approved_review_rows(workbook_path: Path) -> dict[tuple[str, int], tuple]:
    workbook = load_workbook(workbook_path, data_only=False)
    try:
        protected = {}
        for sheet in workbook.worksheets:
            headers = [str(cell.value or "").strip().casefold() for cell in sheet[1]]
            decision_columns = [index for index, header in enumerate(headers) if "decision" in header]
            if not decision_columns:
                continue
            for row_number, cells in enumerate(sheet.iter_rows(max_col=sheet.max_column), start=1):
                if row_number == 1:
                    continue
                decisions = {
                    str(cells[index].value or "").strip().casefold()
                    for index in decision_columns
                }
                if not decisions.intersection({"approved", "rejected"}):
                    continue
                protected[(sheet.title, row_number)] = (
                    tuple(headers),
                    tuple((cell.value, cell.data_type) for cell in cells),
                )
        return protected
    finally:
        workbook.close()


def _assert_approved_review_rows_unchanged(before_path: Path, after_path: Path) -> None:
    before = _approved_review_rows(before_path)
    after = _approved_review_rows(after_path)
    for key in before.keys() | after.keys():
        if key[0] == DESTINATIONS_SHEET:
            continue
        old, new = before.get(key), after.get(key)
        if old is not None and new is not None and new[0][:len(old[0])] == old[0] \
                and new[1][:len(old[1])] == old[1]:
            continue
        if old != new:
            raise ValueError(
                f"Workbook preparation changed an approved/rejected row: {key[0]}!{key[1]}."
            )


def excel_review_dropdown_script() -> str:
    visible_fields = ", ".join(f'"{field}"' for field in sorted(VISIBLE_DESCRIPTIVE_FIELDS))
    cases = "\n".join(
        f'            Case "{field}": choices = "{",".join(choices)}"'
        for field, choices in DESCRIPTIVE_DROPDOWN_CHOICES.items()
    )
    return '''
Dim ReviewColorError
ReviewColorError = ""

Function RestoreReviewDropdowns(book)
    On Error Resume Next
    Dim sheet, columnIndex, lastColumn, lastRow, cells, choices, validationType, formula, separator
    RestoreReviewDropdowns = False
    Set sheet = book.Worksheets("''' + DESCRIPTIVE_SHEET + '''")
    If Err.Number <> 0 Then
        Err.Clear
        RestoreReviewDropdowns = True
        Exit Function
    End If
    lastColumn = sheet.Cells(1, sheet.Columns.Count).End(-4159).Column
    lastRow = sheet.UsedRange.Row + sheet.UsedRange.Rows.Count - 1
    If lastRow < 2 Then
        RestoreReviewDropdowns = True
        Exit Function
    End If
    separator = CStr(sheet.Application.International(5))
    For columnIndex = 1 To lastColumn
        Select Case CStr(sheet.Cells(1, columnIndex).Value2)
            Case ''' + visible_fields + ''': sheet.Columns(columnIndex).Hidden = False
        End Select
        choices = ""
        Select Case CStr(sheet.Cells(1, columnIndex).Value2)
''' + cases + '''
        End Select
        If choices <> "" Then
            Set cells = sheet.Range(sheet.Cells(2, columnIndex), sheet.Cells(lastRow, columnIndex))
            Err.Clear
            validationType = cells.Validation.Type
            formula = cells.Validation.Formula1
            If Err.Number <> 0 Or validationType <> 3 Or Replace(CStr(formula), separator, ",") <> choices Then
                Err.Clear
                cells.Validation.Delete
                cells.Validation.Add 3, 1, 1, Join(Split(choices, ","), separator)
            End If
            If Err.Number <> 0 Then Exit Function
            cells.Validation.InCellDropdown = True
            cells.Validation.ShowError = True
            If Err.Number <> 0 Then Exit Function
        End If
    Next
    If Err.Number = 0 Then RestoreReviewDropdowns = True
End Function

Function RestoreReviewColorReferences(book)
    On Error Resume Next
    Dim sheet, rule, formula, updated, matches, match, reference, aliasName, existing, priority, stopRule, currentLocation
    Dim references, identifiers
    RestoreReviewColorReferences = False
    ReviewColorError = ""
    Set references = CreateObject("VBScript.RegExp")
    references.Global = True
    references.IgnoreCase = True
    references.Pattern = "INDIRECT\\(""([^""]+)""\\)"
    Set identifiers = CreateObject("VBScript.RegExp")
    identifiers.Global = True
    identifiers.Pattern = "[^A-Za-z0-9_]"
    For Each sheet In book.Worksheets
        currentLocation = sheet.Name & "!UsedRange"
        For Each rule In sheet.UsedRange.FormatConditions
            If rule.Type = 2 Then
                currentLocation = sheet.Name & "!" & rule.AppliesTo.Address(False, False)
                formula = CStr(rule.Formula1)
                If InStr(formula, "descriptive-source-colors-v1") > 0 Or InStr(formula, "destination-review-colors-v1") > 0 Then
                    updated = formula
                    Set matches = references.Execute(formula)
                    If Err.Number <> 0 Then
                        ReviewColorError = currentLocation & ": " & Err.Description
                        Exit Function
                    End If
                    For Each match In matches
                        reference = match.SubMatches(0)
                        If InStr(reference, "!") = 0 Or InStr(reference, "[") > 0 Then
                            ReviewColorError = currentLocation & ": unsupported reference " & reference
                            Exit Function
                        End If
                        aliasName = "ReviewColor_" & identifiers.Replace(reference, "_")
                        If Len(aliasName) > 255 Then
                            ReviewColorError = currentLocation & ": generated workbook name exceeds Excel's limit"
                            Exit Function
                        End If
                        Set existing = Nothing
                        Err.Clear
                        Set existing = book.Names(aliasName)
                        If Err.Number <> 0 Then
                            Err.Clear
                            Set existing = book.Names.Add(aliasName, "=" & reference, False)
                        ElseIf CStr(existing.RefersTo) <> "=" & reference Then
                            ReviewColorError = currentLocation & ": conflicting workbook name " & aliasName
                            Exit Function
                        End If
                        If Err.Number <> 0 Then
                            ReviewColorError = currentLocation & ": " & Err.Description
                            Exit Function
                        End If
                        updated = Replace(updated, match.Value, aliasName)
                    Next
                    If updated <> formula Then
                        priority = rule.Priority
                        stopRule = rule.StopIfTrue
                        rule.Modify 2, , updated
                        rule.Priority = priority
                        rule.StopIfTrue = stopRule
                        If Err.Number <> 0 Then
                            ReviewColorError = currentLocation & ": " & Err.Description
                            Exit Function
                        End If
                    End If
                End If
            End If
        Next
        If Err.Number <> 0 Then
            ReviewColorError = currentLocation & ": " & Err.Description
            Exit Function
        End If
        currentLocation = sheet.Name & "!UsedRange"
        sheet.Calculate
        If Err.Number <> 0 Then
            ReviewColorError = currentLocation & ": " & Err.Description
            Exit Function
        End If
    Next
    RestoreReviewColorReferences = True
End Function
'''


def review_color_fills(pending_color: str = "FFC7CE") -> tuple[PatternFill, PatternFill]:
    pending = "FF" + pending_color if len(pending_color) == 6 else pending_color
    return (
        PatternFill("solid", fgColor="FFC6EFCE", bgColor="FFC6EFCE"),
        PatternFill("solid", fgColor=pending, bgColor=pending),
    )


def _explicitly_editable_review_fields(worksheet, headers: list[str]) -> list[str]:
    return [
        field for index, field in enumerate(headers, start=1)
        if field and any(
            not worksheet.cell(row=row, column=index).protection.locked
            for row in range(2, worksheet.max_row + 1)
        )
    ]


def apply_review_color_rules(
    worksheet, fields, approved_formula: str, *, pending_color: str = "FFC7CE",
    required_formulas: dict[str, str] | None = None,
) -> None:
    headers = [str(cell.value or "").strip() for cell in worksheet[1]]
    approved_fill, pending_fill = review_color_fills(pending_color)
    editable_fields = _explicitly_editable_review_fields(worksheet, headers) or [
        field for field in fields if field in headers
    ]
    for field in editable_fields:
        if field not in headers:
            continue
        column = get_column_letter(headers.index(field) + 1)
        target = f"{column}2:{column}{max(2, worksheet.max_row)}"
        required = (required_formulas or {}).get(field, "TRUE")
        worksheet.conditional_formatting.add(target, FormulaRule(
            formula=[f"AND({required},{approved_formula})"],
            fill=approved_fill, stopIfTrue=True,
        ))
        worksheet.conditional_formatting.add(target, FormulaRule(
            formula=[f"AND({required},NOT({approved_formula}))"],
            fill=pending_fill,
        ))


def architecture_review_approved_formula(headers, *, legacy=False) -> str:
    required = ("approved_classification", "approved_block", "review_decision", "allocation_class",
                "owning_target", "allocation_rationale", "lineage_mode")
    if not set(required).issubset(headers):
        return "FALSE"
    def column(field):
        return "$" + get_column_letter(headers.index(field) + 1) + "2"
    classification, block, decision, allocation, target, rationale, lineage = (
        column(field) for field in required
    )
    decision_valid = f'{decision}="approved"' if legacy else f'OR({decision}="approved",{decision}="reassigned")'
    owner_valid = f'{block}<>""' if legacy else \
        f'OR({block}<>"",AND({allocation}="top_digital_architecture",{classification}="Digital"))'
    marker = "" if legacy else 'N("architecture-review-colors-v1")=0,'
    return (
        f'AND({marker}{decision_valid},'
        f'OR({classification}="Analog",{classification}="Digital",{classification}="System"),'
        f'{owner_valid},'
        f'OR({allocation}="system_level",{allocation}="top_digital_architecture",'
        f'{allocation}="top_analog_architecture",{allocation}="block_local_digital",'
        f'{allocation}="block_local_analog",{allocation}="descriptive_only"),'
        f'OR(AND({allocation}="system_level",{target}="SRS"),'
        f'AND({allocation}="top_digital_architecture",{target}="DRS"),'
        f'AND({allocation}="top_analog_architecture",{target}="ARS"),'
        f'AND({allocation}="block_local_digital",{target}="Digital IPOS"),'
        f'AND({allocation}="block_local_analog",{target}="Analog IPOS"),'
        f'AND({allocation}="descriptive_only",{target}="none")),'
        f'{rationale}<>"",LEFT({rationale},16)<>"REVIEW_REQUIRED:",{lineage}<>"",'
        f'NOT(AND(OR({block}="System",{block}="Digital",{block}="Analog"),{block}<>{classification})))'
    )


def apply_architecture_review_color_rules(workbook) -> None:
    if ARCHITECTURE_SHEET not in workbook.sheetnames:
        return
    sheet = workbook[ARCHITECTURE_SHEET]
    headers = [str(cell.value or "").strip() for cell in sheet[1]]
    legacy = architecture_review_approved_formula(headers, legacy=True)
    old_formulas = {f"AND(TRUE,{legacy})", f"AND(TRUE,NOT({legacy}))"}
    for area in list(sheet.conditional_formatting):
        key = str(area.sqref)
        rules = sheet.conditional_formatting[key]
        rules[:] = [rule for rule in rules if not any(
            "architecture-review-colors-v1" in formula or formula in old_formulas for formula in rule.formula or [])]
        if not rules:
            del sheet.conditional_formatting[key]
    apply_review_color_rules(sheet, [field for field in headers if field in EDITABLE_FIELDS],
                             architecture_review_approved_formula(headers))


def _descriptive_approved_formula(workbook) -> str:
    if DESCRIPTIVE_SHEET not in workbook.sheetnames:
        return "FALSE"
    sheet = workbook[DESCRIPTIVE_SHEET]
    headers = [str(cell.value or "") for cell in sheet[1]]
    future_headers = headers + [field for field in (*DESCRIPTIVE_SCOPE_FIELDS, CLASSIFICATION_FIELD)
                               if field not in headers]
    def column(field):
        return "$" + get_column_letter(future_headers.index(field) + 1) + "2"
    decision, owner, domain, scope = (
        column("review_decision"), column("mapped_block"), column("domain"), column(CLASSIFICATION_FIELD),
    )
    owner_valid = f'AND({owner}<>"",NOT(OR({owner}="System",{owner}="Digital",' \
                  f'{owner}="Analog",{owner}="Unassigned")))'
    domains = ",".join(f'EXACT({domain},"{value}")' for value in ("digital", "analog", "mixed_signal", "system"))
    marker = "descriptive-source-colors-v1"
    approved = f'AND(N("{marker}")=0,EXACT({decision},"approved"),OR({domains}),' \
               f'OR(EXACT({scope},"shared"),AND(EXACT({scope},"block_local"),{owner_valid})))'
    return approved


def apply_descriptive_review_color_rules(workbook) -> None:
    """Show valid source approval, independently of destination approval."""
    if DESCRIPTIVE_SHEET not in workbook.sheetnames:
        return
    sheet = workbook[DESCRIPTIVE_SHEET]
    marker = "descriptive-source-colors-v1"
    for target in list(sheet.conditional_formatting):
        key = str(target.sqref)
        rules = sheet.conditional_formatting[key]
        rules[:] = [rule for rule in rules if not any(marker in formula for formula in rule.formula or [])]
        if not rules:
            del sheet.conditional_formatting[key]
    headers = [str(cell.value or "") for cell in sheet[1]]
    fields = ("review_decision", "mapped_block", "domain", "review_rationale", CLASSIFICATION_FIELD)
    apply_review_color_rules(sheet, [field for field in fields if field in headers],
                             _descriptive_approved_formula(workbook), pending_color="FFF2CC")


def apply_destination_review_color_rules(workbook) -> None:
    if DESTINATIONS_SHEET not in workbook.sheetnames:
        return
    sheet = workbook[DESTINATIONS_SHEET]
    headers = [str(cell.value or "") for cell in sheet[1]]
    if not set(PROPOSAL_FIELDS).issubset(headers):
        return
    marker = "destination-review-colors-v1"

    def column(field):
        return "$" + get_column_letter(headers.index(field) + 1) + "2"

    record_id, use_id = column("record_id"), column("use_id")
    document, block, role = column("document"), column("block"), column("role")
    document_roles = ",".join(
        f'AND(EXACT({document},"{document_name}"),OR(' +
        ",".join(f'EXACT({role},"{role_name}")' for role_name in roles) + "))"
        for document_name, roles in DOCUMENT_ROLES.items()
    )
    concrete = f'AND({block}<>"",' \
               f'NOT(OR({block}="System",{block}="Digital",{block}="Analog",{block}="Unassigned")))'
    needs_block = f'OR(EXACT({document},"IPOS"),AND(OR(EXACT({document},"DRS"),' \
                  f'EXACT({document},"ARS")),EXACT({role},"functions")))'
    domains = ",".join(f'EXACT({column("domain")},"{value}")'
                       for value in ("digital", "analog", "mixed_signal", "system"))
    start, end, excerpt = column("start"), column("end"), column("excerpt")
    record_column = get_column_letter(headers.index("record_id") + 1)
    use_column = get_column_letter(headers.index("use_id") + 1)
    last = max(2, sheet.max_row)
    approved = (
        f'IFERROR(AND(N("{marker}")=0,EXACT({column("review_decision")},"approved"),'
        f'EXACT({column("support_status")},"ready"),{column("use_id")}<>"",'
        f'{record_id}<>"",'
        f'COUNTIFS(${record_column}$2:${record_column}${last},{column("record_id")},'
        f'${use_column}$2:${use_column}${last},{use_id})=1,'
        f'OR({document_roles}),OR({domains}),'
        f'IF({needs_block},{concrete},OR({block}="",{concrete})),'
        f'VALUE({start})>=0,VALUE({end})>VALUE({start}),'
        f'LEN({excerpt})=VALUE({end})-VALUE({start})),FALSE)'
    )
    for target in list(sheet.conditional_formatting):
        key = str(target.sqref)
        rules = sheet.conditional_formatting[key]
        rules[:] = [rule for rule in rules if not any(marker in formula for formula in rule.formula or [])]
        if not rules:
            del sheet.conditional_formatting[key]
    apply_review_color_rules(sheet, ("review_decision", "rationale"), approved, pending_color="FFF2CC")


def apply_other_local_review_color_rules(workbook) -> None:
    for sheet in workbook.worksheets:
        if sheet.title in {ARCHITECTURE_SHEET, DESCRIPTIVE_SHEET, DESTINATIONS_SHEET}:
            continue
        headers = [str(cell.value or "").strip() for cell in sheet[1]]
        decision_fields = [
            field for field in headers
            if field == "review_decision" or field.endswith("_review_decision")
        ]
        editable_fields = _explicitly_editable_review_fields(sheet, headers)
        if not decision_fields or not editable_fields:
            continue
        marker = "figure-local-review-colors-v1"
        decision_checks = [
            f'EXACT(${get_column_letter(headers.index(field) + 1)}2,"approved")'
            for field in decision_fields
        ]
        approved = f'AND(N("{marker}")=0,{",".join(decision_checks)})'
        for target in list(sheet.conditional_formatting):
            key = str(target.sqref)
            rules = sheet.conditional_formatting[key]
            rules[:] = [
                rule for rule in rules
                if not any(
                    marker in formula or "FigureValidatedApproval" in formula or "FigureBaseline_" in formula
                    for formula in rule.formula or []
                )
            ]
            if not rules:
                del sheet.conditional_formatting[key]
        apply_review_color_rules(sheet, editable_fields, approved, pending_color="F4B183")


def _review_color_package_updates(archive, initial_updates=None) -> dict[str, bytes]:
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    qualified = "{" + namespace + "}"
    initial_updates = initial_updates or {}
    package = BytesIO()
    with zipfile.ZipFile(package, "w") as output:
        for info in archive.infolist():
            output.writestr(deepcopy(info), initial_updates.get(info.filename, archive.read(info.filename)))
        for name, content in initial_updates.items():
            if name not in archive.namelist():
                output.writestr(name, content)
    package.seek(0)
    workbook = load_workbook(package, data_only=False)
    try:
        apply_architecture_review_color_rules(workbook)
        apply_descriptive_review_color_rules(workbook)
        apply_destination_review_color_rules(workbook)
        apply_other_local_review_color_rules(workbook)
        styles_xml = initial_updates.get("xl/styles.xml", archive.read("xl/styles.xml")).decode("utf-8")
        styles = ElementTree.fromstring(styles_xml)
        dxfs = styles.find(qualified + "dxfs")

        def identity(node):
            return (node.tag.split("}")[-1], tuple(sorted(node.attrib.items())), node.text or "",
                    tuple(identity(child) for child in node))

        existing = list(dxfs) if dxfs is not None else []
        style_ids = {identity(node): index for index, node in enumerate(existing)}
        additions = []
        updates = {}
        book_xml = initial_updates.get("xl/workbook.xml", archive.read("xl/workbook.xml")).decode("utf-8")
        book = ElementTree.fromstring(book_xml)
        links = ElementTree.fromstring(initial_updates.get(
            "xl/_rels/workbook.xml.rels", archive.read("xl/_rels/workbook.xml.rels")))
        relationship = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        markers = (
            "architecture-review-colors-v1", "descriptive-source-colors-v1",
            "destination-review-colors-v1", "figure-local-review-colors-v1",
        )
        for sheet_name in (ARCHITECTURE_SHEET, DESCRIPTIVE_SHEET, DESTINATIONS_SHEET, FIGURE_REVIEW_SHEET):
            if sheet_name not in workbook.sheetnames:
                continue
            entry = next(node for node in book.find(qualified + "sheets") if node.get("name") == sheet_name)
            target = next(node.get("Target") for node in links if node.get("Id") == entry.get(relationship))
            member = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
            xml = initial_updates.get(member, archive.read(member) if member in archive.namelist() else b"").decode("utf-8")
            original = xml
            legacy_formulas = set()
            if sheet_name == ARCHITECTURE_SHEET:
                legacy = architecture_review_approved_formula(
                    [str(cell.value or "").strip() for cell in workbook[sheet_name][1]], legacy=True)
                legacy_formulas = {f"AND(TRUE,{legacy})", f"AND(TRUE,NOT({legacy}))"}

            def owned_rule(rule):
                if any(marker in rule for marker in markers):
                    return True
                node = ElementTree.fromstring(f'<wrapper xmlns="{namespace}">' + rule + "</wrapper>")
                return any(
                    (formula.text or "") in legacy_formulas
                    or "FigureValidatedApproval" in (formula.text or "")
                    or "FigureBaseline_" in (formula.text or "")
                    for formula in node.iter(qualified + "formula")
                )

            def remove_owned(match):
                block = re.sub(
                    r"<cfRule\b[^>]*(?:/>|>.*?</cfRule>)",
                    lambda rule: "" if owned_rule(rule[0]) else rule[0],
                    match[0], flags=re.S,
                )
                return block if "<cfRule" in block else ""

            xml = re.sub(r"<conditionalFormatting\b[^>]*>.*?</conditionalFormatting>",
                         remove_owned, xml, flags=re.S)
            blocks = []
            for area in workbook[sheet_name].conditional_formatting:
                rules_xml = []
                for rule in workbook[sheet_name].conditional_formatting[area]:
                    if not any(marker in formula for formula in rule.formula or [] for marker in markers):
                        continue
                    differential = ElementTree.fromstring(tostring(rule.dxf.to_tree()))
                    key = identity(differential)
                    if key not in style_ids:
                        style_ids[key] = len(existing) + len(additions)
                        additions.append(tostring(rule.dxf.to_tree()).decode("utf-8"))
                    rule.dxfId = style_ids[key]
                    rule.priority = 1 if rule.stopIfTrue else 2
                    rules_xml.append(tostring(rule.to_tree()).decode("utf-8"))
                if rules_xml:
                    blocks.append("<conditionalFormatting sqref=" + quoteattr(str(area.sqref)) + ">"
                                  + "".join(rules_xml) + "</conditionalFormatting>")
            if blocks:
                boundary = next(value for value in ("<dataValidations", "<hyperlinks", "<printOptions",
                    "<pageMargins", "<pageSetup", "<headerFooter", "<drawing", "<extLst", "</worksheet>") if value in xml)
                xml = xml.replace(boundary, "".join(blocks) + boundary, 1)
            if sheet_name == DESCRIPTIVE_SHEET:
                xml = _update_descriptive_dropdowns(
                    xml, [str(cell.value or "").strip() for cell in workbook[sheet_name][1]],
                    workbook[sheet_name].max_row,
                )
            if xml != original:
                updates[member] = xml.encode("utf-8")
        if additions:
            count = len(existing) + len(additions)
            match = re.search(r"<dxfs\b[^>]*(?:/>|>.*?</dxfs>)", styles_xml, re.S)
            if match:
                body = re.sub(r"^<dxfs\b[^>]*>|</dxfs>$", "", match[0]) if not match[0].endswith("/>") else ""
                replacement = f'<dxfs count="{count}">' + body + "".join(additions) + "</dxfs>"
                styles_xml = styles_xml[:match.start()] + replacement + styles_xml[match.end():]
            else:
                boundary = next(value for value in ("<tableStyles", "<colors", "<extLst", "</styleSheet>") if value in styles_xml)
                styles_xml = styles_xml.replace(boundary, f'<dxfs count="{count}">' + "".join(additions) + "</dxfs>" + boundary, 1)
            updates["xl/styles.xml"] = styles_xml.encode("utf-8")
        calculation = book.find(qualified + "calcPr")
        attributes = dict(calculation.attrib) if calculation is not None else {}
        attributes.update(calcMode="auto", fullCalcOnLoad="1", forceFullCalc="1")
        replacement = ElementTree.tostring(ElementTree.Element("calcPr", attributes), encoding="unicode")
        updated_book = re.sub(r"<calcPr\b[^>]*(?:/>|>.*?</calcPr>)", lambda match: replacement, book_xml, count=1, flags=re.S) \
            if calculation is not None else book_xml.replace("</workbook>", replacement + "</workbook>", 1)
        if updated_book != book_xml:
            updates["xl/workbook.xml"] = updated_book.encode("utf-8")
        for content in updates.values():
            ElementTree.fromstring(content)
        return updates
    finally:
        workbook.close()


def _review_dropdown_package_updates(archive) -> dict[str, bytes]:
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    relationship = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    book = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    entry = next((node for node in book.find(namespace + "sheets") if node.get("name") == DESCRIPTIVE_SHEET), None)
    if entry is None:
        return {}
    links = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    target = next(node.get("Target") for node in links if node.get("Id") == entry.get(relationship))
    member = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
    original = archive.read(member).decode("utf-8")
    sheet = ElementTree.fromstring(original)
    rows = sheet.find(namespace + "sheetData")
    if rows is None or not len(rows):
        return {}
    strings = []
    if "xl/sharedStrings.xml" in archive.namelist():
        strings = ["".join(node.itertext()) for node in ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))]
    headers = []
    for cell in rows[0]:
        if cell.get("t") == "s":
            value = strings[int(cell.find(namespace + "v").text)]
        else:
            value = "".join(node.text or "" for node in cell.iter(namespace + "t"))
        headers.append(value)
    last_row = max(int(row.get("r", "0")) for row in rows)
    updated = _update_descriptive_dropdowns(original, headers, last_row)
    return {member: updated.encode("utf-8")} if updated != original else {}


def refresh_workbook_review_colors(workbook_path: Path, *, backup_path: Path, dropdowns_only: bool = False) -> bool:
    """Refresh review colors/dropdowns without rewriting native cell data."""
    lock = workbook_path.with_name("~$" + workbook_path.name)
    if lock.exists():
        raise ValueError("Save and close Excel before refreshing review colors.")
    before = workbook_path.read_bytes()
    with zipfile.ZipFile(BytesIO(before)) as archive:
        updates = _review_dropdown_package_updates(archive) if dropdowns_only else _review_color_package_updates(archive)
        if not updates:
            return False
        with NamedTemporaryFile(suffix=".xlsx", dir=workbook_path.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
        try:
            with zipfile.ZipFile(temporary_path, "w") as output:
                for info in archive.infolist():
                    output.writestr(deepcopy(info), updates.get(info.filename, archive.read(info.filename)))
            if lock.exists() or workbook_path.read_bytes() != before:
                raise ValueError("Workbook changed or reopened; no review colors installed.")
            if backup_path.exists():
                raise ValueError("Review backup already exists; choose a new backup path.")
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(workbook_path, backup_path)
            if lock.exists() or workbook_path.read_bytes() != before:
                raise ValueError("Workbook changed during backup; no review colors installed.")
            os.replace(temporary_path, workbook_path)
        finally:
            temporary_path.unlink(missing_ok=True)
    return True


def architecture_review_profile(draft: dict, profile: dict, *, workbook_path: Path) -> dict:
    """Stage catalogue-listed draft definitions; persistence requires explicit approval."""
    from descriptive_text_origin import SOURCE_INVENTORY_RULE

    result = deepcopy(profile)
    current = result.setdefault("block_defs", {})
    candidates = draft.get("block_defs", {})
    if not isinstance(current, dict) or not isinstance(candidates, dict):
        raise ValueError("Architecture block_defs must be a mapping.")
    workbook = load_workbook(workbook_path, read_only=True, data_only=False)
    try:
        catalogue = set(_review_catalogue(workbook)) - set(LEVEL_CHOICES) - {"Unassigned"}
    finally:
        workbook.close()
    for name, definition in candidates.items():
        if (name in catalogue and isinstance(definition, dict)
            and definition.get("inventory_discovery_rule") == SOURCE_INVENTORY_RULE):
            current[name] = deepcopy(definition)
            continue
        if name in catalogue and name not in current:
            if not isinstance(definition, dict):
                raise ValueError("Invalid draft architecture block definition: " + str(name))
            current[name] = deepcopy(definition)
    if "source_inventory_audit" in draft:
        result["source_inventory_audit"] = deepcopy(draft["source_inventory_audit"])
    for field in ("descriptive_source_audit", "descriptive_source_audit_rule"):
        if field in draft:
            result[field] = deepcopy(draft[field])
    return result


def _review_catalogue(workbook) -> list[str]:
    if "Approved Block Choices" not in workbook.sheetnames:
        raise ValueError("The canonical Approved Block Choices catalogue is missing.")
    sheet = workbook["Approved Block Choices"]
    values = [str(row[0].value) for row in sheet.iter_rows(min_row=2) if row[0].value not in (None, "")]
    if not values or len(values) != len(set(values)):
        raise ValueError("Approved Block Choices is empty or contains duplicate choices.")
    return values


def write_descriptive_review_sheet(workbook_path: Path, draft: dict) -> Path | None:
    records = draft.get("governed_source_context", {}).get("records", [])
    audit_sheets = {}
    workbook = load_workbook(workbook_path)
    try:
        for name in ("Descriptive Source Audit", "Architecture Inventory Audit"):
            if name in workbook.sheetnames:
                legacy_sheet = workbook[name]
                values = list(legacy_sheet.iter_rows(values_only=True))
                if values and values[0] and any(value is not None for value in values[0]):
                    audit_sheets[name] = (
                        [str(value or "") for value in values[0]],
                        [[value for value in row] for row in values[1:] if any(value is not None for value in row)],
                    )
        if DESCRIPTIVE_SHEET in workbook.sheetnames:
            raise ValueError("Descriptive review sheet already exists; do not overwrite reviewer decisions.")
        sheet = workbook.create_sheet(DESCRIPTIVE_SHEET)
        if "Approved Block Choices" not in workbook.sheetnames:
            choices = workbook.create_sheet("Approved Block Choices")
            choices.append(["approved_block choices"])
            for name in [*LEVEL_CHOICES, *descriptive_block_choices(draft)]:
                choices.append([name])
            choices.sheet_state = "hidden"
        source_fields = {"record_id"} | {
            field for record in records for field in record if field not in DESCRIPTIVE_REVIEW_FIELDS
        }
        completion_fields = {
            "previous_context_records_json", "source_context_refresh_rule", "source_tag_id", "source_content_class",
        }
        fields = (list(DESCRIPTIVE_REVIEW_FIELDS) + sorted(source_fields - completion_fields)
                  + sorted(source_fields & completion_fields))
        sheet.append(fields)
        for record in records:
            defaults = {"evidence_scope": "block_local", "approved_uses_json": "[]"}
            values = [json.dumps(record[field], sort_keys=True) if isinstance(record.get(field), (dict, list))
                      else str(record.get(field, defaults.get(field, ""))) for field in fields]
            if any(len(value) > 32767 for value in values):
                raise ValueError("Descriptive source/review data exceeds the Excel cell limit; no truncation applied.")
            sheet.append(values)
        for row in sheet.iter_rows(min_row=2):
            for field, cell in zip(fields, row):
                cell.data_type = "s"
                cell.protection = Protection(locked=field not in DESCRIPTIVE_REVIEW_FIELDS)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                if field in DESCRIPTIVE_REVIEW_FIELDS:
                    cell.fill = PatternFill("solid", fgColor="FFF2CC")
        for column, field in enumerate(fields, 1):
            sheet.column_dimensions[get_column_letter(column)].width = 75 if field == "statement" else 28
        sheet.freeze_panes = "E2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.protection.sheet = False
        if "descriptive_source_audit" in draft:
            audit_fields = ["review_row", "record_id", "review_decision", "section", "source_file",
                            "context_status", "native_candidate_ids", "gap", "preserved_rejection"]
            audit_rows = []
            for entry in draft["descriptive_source_audit"]:
                values = [json.dumps(entry.get(field)) if isinstance(entry.get(field), list)
                          else str(entry.get(field, "")) for field in audit_fields]
                if any(len(value) > 32767 for value in values):
                    raise ValueError("Descriptive source audit exceeds the Excel cell limit; no truncation applied.")
                audit_rows.append(values)
            audit_sheets["Descriptive Source Audit"] = (audit_fields, audit_rows)
        if "source_inventory_audit" in draft:
            inventory_fields = ["block", "inventory_status", "candidate_requirement_count",
                                "source_record_ids", "function", "origin_gaps", "inventory_origin_gaps"]
            inventory_rows = []
            for entry in draft["source_inventory_audit"]:
                definition = draft.get("block_defs", {}).get(entry["block"], {})
                values = [
                    entry["block"], entry["status"], definition.get("candidate_requirement_count", ""),
                    json.dumps(entry.get("source_record_ids", [])), str(definition.get("function", "")),
                    json.dumps(entry.get("origin_gaps", [])), json.dumps(entry.get("inventory_origin_gaps", {})),
                ]
                if any(len(str(value)) > 32767 for value in values):
                    raise ValueError("Architecture inventory audit exceeds the Excel cell limit; no truncation applied.")
                inventory_rows.append([str(value) for value in values])
            audit_sheets["Architecture Inventory Audit"] = (inventory_fields, inventory_rows)
        for field in ("review_decision", "domain"):
            column = fields.index(field) + 1
            validation = DataValidation(type="list", formula1='"' + ",".join(DESCRIPTIVE_DROPDOWN_CHOICES[field]) + '"',
                                        allow_blank=False, showDropDown=False)
            validation.showErrorMessage = True
            sheet.add_data_validation(validation)
            validation.add(f"{get_column_letter(column)}2:{get_column_letter(column)}{max(2, len(records) + 1)}")
        apply_descriptive_review_color_rules(workbook)
        apply_other_local_review_color_rules(workbook)
        from review_audit_report import update_review_audit_report

        try:
            report_path = update_review_audit_report(
                workbook_path,
                audit_sheets,
                remove_sheets=("Descriptive Source Audit", "Architecture Inventory Audit"),
            )
        except (OSError, ValueError, KeyError, zipfile.BadZipFile,
                IllegalCharacterError, InvalidFileException) as exc:
            print(f"[WARN] Informational audit report could not be updated; review continues: {exc}")
            report_path = None
        else:
            for name in ("Descriptive Source Audit", "Architecture Inventory Audit"):
                if name in workbook.sheetnames:
                    del workbook[name]
        workbook.save(workbook_path)
    finally:
        workbook.close()
    with TemporaryDirectory() as directory:
        upgrade_descriptive_review_fields(
            workbook_path, draft, draft, backup_path=Path(directory) / "initial_review.xlsx",
        )
    return report_path


def _read_destination_rows(workbook, originals: dict) -> dict:
    sheet = workbook[DESTINATIONS_SHEET]
    if tuple(cell.value for cell in sheet[1][:len(DESTINATION_FIELDS)]) != DESTINATION_FIELDS:
        raise ValueError("Shared destination columns differ from the governed schema.")
    grouped = {identity: [] for identity in originals}
    proposal_format = tuple(cell.value for cell in sheet[1][:len(PROPOSAL_FIELDS)]) == PROPOSAL_FIELDS
    fields = PROPOSAL_FIELDS if proposal_format else DESTINATION_FIELDS
    for cells in sheet.iter_rows(min_row=2, max_col=len(fields)):
        if not any(cell.value not in (None, "") for cell in cells):
            continue
        if any(cell.data_type == "f" for cell in cells):
            raise ValueError("Formulas are not allowed in shared destinations.")
        values = {field: "" if cell.value is None else str(cell.value)
                  for field, cell in zip(fields, cells)}
        if "review_decision" in fields and values["review_decision"] not in {"pending", "approved", "rejected"}:
            cell = cells[fields.index("review_decision")]
            raise ValueError(
                f"{DESTINATIONS_SHEET}!{cell.coordinate} (review_decision): "
                "choose pending, approved or rejected."
            )
        identity = values["record_id"]
        if identity not in originals:
            raise ValueError("Unknown descriptive destination record: " + identity)
        grouped[identity].append(values)
    return grouped


def _descriptive_review_error(
    findings: list[str],
    headers: list[str],
    row_numbers: dict[str, int],
) -> str:
    instructions = {
        "governed_source_context_invalid_review_decision": ("review_decision", "choose pending, approved or rejected"),
        "governed_source_context_required_review_pending": (
            "review_decision", "choose approved or rejected for this required review item"),
    }
    messages = []
    seen = set()
    for finding in findings:
        code, _, details = finding.partition(":")
        identity, _, _ = details.partition(":")
        identity = identity.strip()
        if code in instructions and identity in row_numbers:
            field, instruction = instructions[code]
            address = f"{get_column_letter(headers.index(field) + 1)}{row_numbers[identity]}"
            message = f"{DESCRIPTIVE_SHEET}!{address} ({field}): {instruction}."
            if message not in seen:
                messages.append(message)
                seen.add(message)
        else:
            if finding not in seen:
                messages.append(finding)
                seen.add(finding)
    return "\n".join(messages)


def reviewed_descriptive_context(
    workbook_path: Path, draft: dict, profile: dict, *, for_proposals: bool = False,
    for_refresh: bool = False,
) -> dict | None:
    if for_refresh and not for_proposals:
        raise ValueError("Historical review readback is preparation-only, not an admission bypass.")
    context = draft.get("governed_source_context")
    if context is None:
        return None
    lock_path = workbook_path.with_name("~$" + workbook_path.name)
    if lock_path.exists():
        raise ValueError("Save and close the architecture workbook before descriptive admission.")
    workbook = load_workbook(workbook_path, data_only=False)
    try:
        if DESCRIPTIVE_SHEET not in workbook.sheetnames:
            raise ValueError("Architecture workbook is missing Descriptive Content Review.")
        sheet = workbook[DESCRIPTIVE_SHEET]
        headers = [str(cell.value or "") for cell in sheet[1]]
        review_fields = set(DESCRIPTIVE_REVIEW_FIELDS)
        structured = DESTINATIONS_SHEET in workbook.sheetnames
        if structured != (CLASSIFICATION_FIELD in headers):
            raise ValueError("Incomplete structured descriptive review; upgrade the workbook.")
        if structured:
            review_fields.add(CLASSIFICATION_FIELD)
        if not (set(headers) & set(DESCRIPTIVE_SCOPE_FIELDS)):
            review_fields -= set(DESCRIPTIVE_SCOPE_FIELDS)
        expected_fields = review_fields | {"record_id"} | {
            field for record in context["records"] for field in record
        }
        if len(headers) != len(set(headers)) or set(headers) != expected_fields:
            raise ValueError("Descriptive review columns differ from the draft.")
        originals = {record["record_id"]: record for record in context["records"]}
        if len(originals) != len(context["records"]):
            raise ValueError("Duplicate descriptive candidate in draft.")
        destinations = _read_destination_rows(workbook, originals) if structured else {}
        reviewed = {}
        row_numbers = {}
        for cells in sheet.iter_rows(min_row=2):
            if not any(cell.value is not None for cell in cells):
                continue
            if any(cell.data_type == "f" for cell in cells):
                raise ValueError("Formulas are not allowed in descriptive review.")
            values = {field: "" if cell.value is None else str(cell.value) for field, cell in zip(headers, cells)}
            identity = values.get("record_id")
            if identity not in originals or identity in reviewed:
                raise ValueError("Unknown or duplicate descriptive candidate.")
            original = originals[identity]
            row_numbers[identity] = cells[0].row
            for field in expected_fields - review_fields:
                expected = original.get(field, "")
                expected = json.dumps(expected, sort_keys=True) if isinstance(expected, (dict, list)) else str(expected)
                if values[field] != expected:
                    raise ValueError("Descriptive candidate text/provenance was changed: " + identity)
            edits = {field: values[field].strip() for field in review_fields}
            if structured:
                classification = edits.pop(CLASSIFICATION_FIELD)
                if classification not in DESCRIPTIVE_SCOPES:
                    address = f"{DESCRIPTIVE_SHEET}!{get_column_letter(headers.index(CLASSIFICATION_FIELD) + 1)}{row_numbers[identity]}"
                    raise ValueError(
                        f"{address} ({CLASSIFICATION_FIELD}): choose block_local or shared."
                    )
                if classification != review_classification(dict(original, **edits)):
                    edits["evidence_scope"] = classification
            for field, default in (("evidence_scope", "block_local"), ("approved_uses_json", "[]")):
                if field not in original and edits.get(field) in {"", default}:
                    edits.pop(field, None)
            reviewed[identity] = dict(original, **edits)
        if set(reviewed) != set(originals):
            raise ValueError("Descriptive review is missing candidates.")
        records = [reviewed[record["record_id"]] for record in context["records"]]
        if for_refresh:
            return dict(context, records=records)
        review_findings = [
            finding for record in records
            for finding in validate_governed_source_review(record)
        ]
        if review_findings:
            raise ValueError(_descriptive_review_error(review_findings, headers, row_numbers))
        if structured:
            catalogue = _review_catalogue(workbook)
            baselines = [*context["records"], *profile.get("governed_source_context", {}).get("records", [])]
            for record in records:
                rows = destinations[record["record_id"]]
                if rows and "review_decision" in rows[0]:
                    rows = accepted_destination_rows(record, records, rows, profile, catalogue, baselines,
                                                     discovery=for_proposals)
                record.update(serialize_descriptive_destinations(record, review_classification(record), rows))
                for field, default in (("evidence_scope", "block_local"), ("approved_uses_json", "[]")):
                    if field not in originals[record["record_id"]] and record.get(field) in {"", default}:
                        record.pop(field, None)
        result = dict(context, records=records)
        validation_records = records
        if for_proposals:
            validation_records = [
                dict(record, review_decision="pending") if review_classification(record) == "shared" else record
                for record in records
            ]
        findings = validate_governed_source_context(
            dict(profile, governed_source_context=dict(context, records=validation_records)),
        )
        if findings:
            raise ValueError(_descriptive_review_error(
                findings, headers, row_numbers,
            ))
        return result
    finally:
        workbook.close()


def _review_cell_xml(address: str, value, style: str = "") -> str:
    return (f'<c r="{address}"' + (f' s="{style}"' if style else "")
            + ' t="inlineStr"><is><t xml:space="preserve">' + escape(str(value)).replace("\r", "&#13;") + '</t></is></c>')


def _destination_sheet_xml(rows: list[dict], edit_style: str) -> str:
    last = max(2, len(rows) + 1)
    data = ['<row r="1">' + "".join(
        _review_cell_xml(f"{get_column_letter(index)}1", field)
        for index, field in enumerate(PROPOSAL_FIELDS, 1)
    ) + "</row>"]
    for number in range(2, last + 1):
        values = rows[number - 2] if number - 2 < len(rows) else {}
        cells = "".join(_review_cell_xml(
            f"{get_column_letter(index)}{number}", values.get(field, ""),
            edit_style if field in {"review_decision", "rationale"} else "",
        ) for index, field in enumerate(PROPOSAL_FIELDS, 1))
        data.append(f'<row r="{number}">{cells}</row>')
    decision_column = get_column_letter(PROPOSAL_FIELDS.index("review_decision") + 1)
    columns = "".join(f'<col min="{index}" max="{index}" width="{90 if field == "excerpt" else 35}" '
                      f'customWidth="1" hidden="{0 if field in VISIBLE_PROPOSAL_FIELDS else 1}"/>'
                      for index, field in enumerate(PROPOSAL_FIELDS, 1))
    return (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:x14ac="http://schemas.microsoft.com/office/spreadsheetml/2009/9/ac">'
        f'<dimension ref="A1:O{last}"/><sheetViews><sheetView workbookViewId="0">'
        '<pane xSplit="1" ySplit="1" topLeftCell="B2" activePane="bottomRight" state="frozen"/>'
        '</sheetView></sheetViews><cols>' + columns + '</cols><sheetData>' + "".join(data) + '</sheetData>'
        f'<autoFilter ref="A1:O{last}"/><dataValidations count="1">'
        f'<dataValidation type="list" errorStyle="stop" showErrorMessage="1" showDropDown="0" allowBlank="0" '
        f'sqref="{decision_column}2:{decision_column}{last}"><formula1>"pending,approved,rejected"</formula1>'
        '</dataValidation></dataValidations></worksheet>'
    )


def _xml_error_location(
    xml: str, error: ElementTree.ParseError, sheet_name: str, fallback_column: str
) -> str:
    line_number, column_number = error.position
    lines = xml.splitlines(keepends=True)
    if not 1 <= line_number <= len(lines):
        return f"{sheet_name}!<worksheet-level>"
    offset = sum(len(line) for line in lines[:line_number - 1]) + column_number
    row_start = xml.rfind("<row", 0, min(len(xml), offset + len("<row")))
    if row_start < 0:
        return f"{sheet_name}!<worksheet-level>"
    if row_start + len("<row") < len(xml) and xml[row_start + len("<row")] not in " \t\r\n/>":
        return f"{sheet_name}!<worksheet-level>"
    row_open_end = xml.find(">", row_start)
    if row_open_end < 0:
        return f"{sheet_name}!<worksheet-level>"
    row_match = re.search(r'\br="(\d+)"', xml[row_start:row_open_end + 1])
    if row_match is None:
        return f"{sheet_name}!<worksheet-level>"
    row_number = row_match.group(1)
    row_end = xml.find("</row>", row_open_end)
    if row_end < 0:
        row_end = len(xml)
    elif offset > row_end + len("</row>"):
        return f"{sheet_name}!<worksheet-level>"
    relative_offset = offset - row_start
    row_xml = xml[row_start:row_end]
    for cell_match in re.finditer(
        r'<c\b[^>]*\br="([A-Z]+\d+)"[^>]*(?:/>|>.*?</c>)', row_xml, re.S
    ):
        if cell_match.start() <= relative_offset <= cell_match.end():
            return f"{sheet_name}!{cell_match.group(1)}"
    return f"{sheet_name} row {row_number} (review cell {fallback_column}{row_number})"


def _restore_frozen_active_selection(xml: str) -> str:
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    views = ElementTree.fromstring(xml).find(namespace + "sheetViews")
    if views is None:
        return xml
    changed = False
    for view in views:
        pane = view.find(namespace + "pane")
        if pane is None or pane.get("state") not in {"frozen", "frozenSplit"}:
            continue
        horizontal, vertical = float(pane.get("xSplit", "0")), float(pane.get("ySplit", "0"))
        if not horizontal.is_integer() or not vertical.is_integer() or not (horizontal or vertical):
            continue
        active_pane = pane.get("activePane", "topLeft")
        selections = view.findall(namespace + "selection")
        selected = next((selection for selection in selections
                         if selection.get("pane", "topLeft") == active_pane and selection.get("activeCell")), None)
        if selected is None:
            continue
        column, row = coordinate_from_string(selected.get("activeCell"))
        right = horizontal and column_index_from_string(column) > horizontal
        bottom = vertical and row > vertical
        correct_pane = ("bottom" if bottom else "top") + ("Right" if right else "Left")
        if correct_pane == active_pane:
            continue
        previous = next((selection for selection in selections if selection.get("pane") == correct_pane), None)
        if previous is not None:
            previous.set("pane", active_pane)
        selected.set("pane", correct_pane)
        pane.set("activePane", correct_pane)
        changed = True
    if not changed:
        return xml
    replacement = ElementTree.tostring(views, encoding="unicode").replace("ns0:", "").replace(":ns0", "")
    return re.sub(r"<sheetViews\b[^>]*>.*?</sheetViews>", lambda match: replacement, xml, count=1, flags=re.S)


def _update_descriptive_dropdowns(xml: str, headers: list[str], last_row: int) -> str:
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    for field, choices in DESCRIPTIVE_DROPDOWN_CHOICES.items():
        if field not in headers:
            continue
        index = headers.index(field) + 1
        column = get_column_letter(index)
        target = f"{column}2:{column}{max(last_row, 2)}"
        root = ElementTree.fromstring(xml)
        container = root.find(namespace + "dataValidations")
        formula = '"' + ",".join(choices) + '"'
        matching = []
        for entry in container if container is not None else ():
            ranges = list(MultiCellRange(entry.get("sqref", "")).ranges)
            if any(area.min_col <= index <= area.max_col and area.max_row >= 2 for area in ranges):
                if any(area.min_col != index or area.max_col != index or area.min_row < 2 for area in ranges):
                    raise ValueError("Descriptive dropdown overlaps unrelated cells: " + field)
                matching.append(entry)
        if len(matching) == 1:
            entry = matching[0]
            actual_formula = entry.find(namespace + "formula1")
            if (entry.get("sqref") == target and entry.get("type") == "list"
                    and entry.get("showDropDown") == "0" and entry.get("showErrorMessage") == "1"
                    and actual_formula is not None and actual_formula.text == formula):
                continue
        attributes = dict(matching[0].attrib) if matching else {}
        attributes.update(type="list", sqref=target, showDropDown="0", showErrorMessage="1", allowBlank="0")
        replacement = ElementTree.Element(namespace + "dataValidation", attributes)
        ElementTree.SubElement(replacement, namespace + "formula1").text = formula
        replacement_xml = ElementTree.tostring(replacement, encoding="unicode")
        expected_keys = {tuple(sorted(entry.attrib.items())) for entry in matching}
        inserted = False

        def replace_rule(match):
            nonlocal inserted
            wrapper = f'<wrapper xmlns="{namespace[1:-1]}" xmlns:xr="http://schemas.microsoft.com/office/spreadsheetml/2014/revision">'
            node = ElementTree.fromstring(wrapper + match[0] + '</wrapper>')[0]
            if tuple(sorted(node.attrib.items())) not in expected_keys:
                return match[0]
            if inserted:
                return ""
            inserted = True
            return replacement_xml

        pattern = r"<dataValidation\b[^>]*(?:/>|>.*?</dataValidation>)"
        if container is not None:
            match = re.search(r"<dataValidations\b[^>]*>.*?</dataValidations>", xml, re.S)
            if match is None:
                raise ValueError("Unsupported descriptive validation container")
            body = re.sub(pattern, replace_rule, match[0], flags=re.S)
            if not inserted:
                body = body.replace("</dataValidations>", replacement_xml + "</dataValidations>", 1)
            count = len(list(container)) - len(matching) + 1
            body = re.sub(r'\bcount="\d+"', f'count="{count}"', body, count=1)
            xml = xml[:match.start()] + body + xml[match.end():]
        else:
            boundary = next(value for value in ("<hyperlinks", "<printOptions", "<pageMargins", "<pageSetup",
                "<headerFooter", "<drawing", "<extLst", "</worksheet>") if value in xml)
            xml = xml.replace(boundary, '<dataValidations count="1">' + replacement_xml + '</dataValidations>' + boundary, 1)
    return _restore_frozen_active_selection(xml)


def _mapped_block_validation_xml(headers: list[str], last_row: int, catalogue: list[str]) -> str:
    column = get_column_letter(headers.index("mapped_block") + 1)
    formula = f'INDIRECT("\'Approved Block Choices\'!$A$2:$A${max(2, len(catalogue) + 1)}")'
    return (f'<dataValidation type="list" errorStyle="stop" showErrorMessage="1" showDropDown="0" allowBlank="1" '
            f'sqref="{column}2:{column}{max(last_row, 2)}" errorTitle="Invalid mapped block" '
            'error="Choose an approved architecture block; leave blank for shared evidence.">'
            f'<formula1>{escape(formula)}</formula1></dataValidation>')


def _update_mapped_block_dropdown(xml: str, headers: list[str], last_row: int, catalogue: list[str]) -> str:
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    root = ElementTree.fromstring(xml)
    container = root.find(namespace + "dataValidations")
    expected = ElementTree.fromstring(_mapped_block_validation_xml(headers, last_row, catalogue))
    column = get_column_letter(headers.index("mapped_block") + 1)
    target = f"{column}2:{column}{max(last_row, 2)}"
    entries = list(container) if container is not None else []
    matching = [value for value in entries if MultiCellRange(value.get("sqref", "")) == MultiCellRange(target)]
    if len(matching) == 1:
        actual = matching[0]
        formula = actual.find(namespace + "formula1")
        if actual.attrib == expected.attrib and formula is not None and formula.text == expected.find("formula1").text:
            return xml
    for entry in matching:
        entries.remove(entry)
    replacements = [ElementTree.tostring(value, encoding="unicode").replace("ns0:", "").replace(":ns0", "")
                    for value in entries]
    replacements.append(_mapped_block_validation_xml(headers, last_row, catalogue))
    replacement = f'<dataValidations count="{len(replacements)}">' + "".join(replacements) + "</dataValidations>"
    if container is not None:
        return re.sub(r"<dataValidations\b[^>]*>.*?</dataValidations>", lambda match: replacement, xml, count=1, flags=re.S)
    boundary = next(value for value in ("<pageMargins", "<pageSetup", "<headerFooter", "<extLst", "</worksheet>") if value in xml)
    return xml.replace(boundary, replacement + boundary, 1)


def _simplify_descriptive_columns(xml: str, headers: list[str]) -> str:
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    old = ElementTree.fromstring(xml).find(namespace + "cols")
    columns = []
    for index, field in enumerate(headers, 1):
        attributes = next((dict(column.attrib) for column in old
                           if int(column.get("min")) <= index <= int(column.get("max"))), {}) if old is not None else {}
        attributes.update(min=str(index), max=str(index), hidden="0" if field in VISIBLE_DESCRIPTIVE_FIELDS else "1")
        if field == "record_id":
            attributes.update(width="45", customWidth="1")
        columns.append("<col " + " ".join(key + "=" + quoteattr(value) for key, value in attributes.items()) + "/>")
    replacement = "<cols>" + "".join(columns) + "</cols>"
    if old is not None:
        return re.sub(r"<cols\b[^>]*>.*?</cols>", lambda match: replacement, xml, count=1, flags=re.S)
    return xml.replace("<sheetData>", replacement + "<sheetData>", 1)


def _structured_review_updates(archive, context: dict, profile: dict, catalogue: list[str],
                               destination_rows: list[dict]) -> dict[str, bytes]:
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    relations = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    book_xml = archive.read("xl/workbook.xml").decode("utf-8")
    book = ElementTree.fromstring(book_xml)
    sheets = book.find("{" + namespace + "}sheets")
    sheet = next(value for value in sheets if value.get("name") == DESCRIPTIVE_SHEET)
    links_xml = archive.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    links = ElementTree.fromstring(links_xml)
    target = next(value.get("Target") for value in links if value.get("Id") == sheet.get("{" + relations + "}id"))
    if target is None:
        raise ValueError("Descriptive worksheet package address is missing.")
    member = posixpath.normpath(posixpath.join("xl", target)) if not target.startswith("/") else target.lstrip("/")
    xml = archive.read(member).decode("utf-8")
    root = ElementTree.fromstring(xml)
    rows = root.find("{" + namespace + "}sheetData")
    if rows is None or not len(rows):
        raise ValueError("Descriptive review sheet is empty.")
    strings = []
    if "xl/sharedStrings.xml" in archive.namelist():
        strings = ["".join(value.itertext()) for value in ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))]

    def cell_text(cell):
        if cell.get("t") == "s":
            return strings[int(cell.find("{" + namespace + "}v").text)]
        return "".join(value.text or "" for value in cell.iter("{" + namespace + "}t"))

    headers = [cell_text(cell) for cell in rows[0]]
    destination = next((value for value in sheets if value.get("name") == DESTINATIONS_SHEET), None)
    if destination is not None:
        target = next(value.get("Target") for value in links if value.get("Id") == destination.get("{" + relations + "}id"))
        if target is None:
            raise ValueError("Shared destination worksheet package address is missing.")
        destination_member = posixpath.normpath(posixpath.join("xl", target)) if not target.startswith("/") else target.lstrip("/")
        destination_xml = archive.read(destination_member).decode("utf-8")
        edit_style = next((row[0].get("s", "") for row in list(rows)[1:] if len(row)), "")
        updated_destination = _destination_sheet_xml(destination_rows, edit_style)
        updated_xml = _update_mapped_block_dropdown(
            _simplify_descriptive_columns(xml, headers), headers, max(int(row.get("r", "0")) for row in rows), catalogue)
        updates = {}
        for name, old, new in ((member, xml, updated_xml), (destination_member, destination_xml, updated_destination)):
            if old != new:
                sheet_name = DESCRIPTIVE_SHEET if name == member else DESTINATIONS_SHEET
                if name == destination_member:
                    fallback_column = get_column_letter(PROPOSAL_FIELDS.index("review_decision") + 1)
                else:
                    fallback_column = (
                        get_column_letter(headers.index("review_decision") + 1)
                        if "review_decision" in headers else "A"
                    )
                try:
                    ElementTree.fromstring(new)
                except ElementTree.ParseError as exc:
                    location = _xml_error_location(new, exc, sheet_name, fallback_column)
                    raise ValueError(f"Invalid worksheet XML near {location}: {exc}") from exc
                updates[name] = new.encode("utf-8")
        return updates
    extra = [field for field in (*DESCRIPTIVE_SCOPE_FIELDS, CLASSIFICATION_FIELD) if field not in headers]
    all_headers = headers + extra
    records = {record["record_id"]: record for record in context["records"]}
    identity_column = get_column_letter(all_headers.index("record_id") + 1)
    edit_style = next((row[0].get("s", "") for row in list(rows)[1:] if len(row)), "")
    locked_style = next((cell.get("s", "") for row in list(rows)[1:] for cell in row
                         if cell.get("r", "").startswith(identity_column) and cell.get("r", "")[len(identity_column):].isdigit()), "")
    for row in rows:
        number = int(row.get("r", "0"))
        record = next((records.get(cell_text(cell)) for cell in row if cell.get("r") == f"{identity_column}{number}"), None)
        if number != 1 and record is None:
            continue
        defaults = dict(record or {}, evidence_scope=(record or {}).get("evidence_scope", "block_local"),
                        approved_uses_json=(record or {}).get("approved_uses_json", "[]"),
                        classification=review_classification(record or {}))
        addition = "".join(_review_cell_xml(
            f"{get_column_letter(all_headers.index(field) + 1)}{number}",
            field if number == 1 else defaults[field],
            "" if number == 1 else edit_style if field == CLASSIFICATION_FIELD else locked_style,
        ) for field in extra)
        pattern = r'(<row\b[^>]*\br="' + str(number) + r'"[^>]*>)(.*?)(</row>)'
        xml, count = re.subn(pattern, lambda match: match[1] + match[2] + addition + match[3], xml, flags=re.S)
        if count != 1:
            raise ValueError("Unsupported descriptive worksheet row encoding.")
    last_row = max(int(row.get("r", "0")) for row in rows)
    extent = f"A1:{get_column_letter(len(all_headers))}{last_row}"
    xml = re.sub(r'(<(?:dimension|autoFilter)\b[^>]*\bref=")[^"]+(")',
                 lambda match: match[1] + extent + match[2], xml)
    hidden = {all_headers.index(field) + 1 for field in DESCRIPTIVE_SCOPE_FIELDS}
    columns = []
    old_cols = root.find("{" + namespace + "}cols")
    for column in old_cols if old_cols is not None else ():
        low, high = int(column.get("min")), int(column.get("max"))
        cuts = sorted({low, high + 1, *(value for index in hidden for value in (index, index + 1) if low <= value <= high)})
        for start, stop in zip(cuts, cuts[1:]):
            attributes = dict(column.attrib, min=str(start), max=str(stop - 1))
            if start in hidden:
                attributes["hidden"] = "1"
            columns.append("<col " + " ".join(key + "=" + quoteattr(value) for key, value in attributes.items()) + "/>")
    for index in hidden:
        if old_cols is None or not any(int(column.get("min")) <= index <= int(column.get("max")) for column in old_cols):
            columns.append(f'<col min="{index}" max="{index}" hidden="1"/>')
    classification_column = get_column_letter(all_headers.index(CLASSIFICATION_FIELD) + 1)
    columns.append(f'<col min="{all_headers.index(CLASSIFICATION_FIELD) + 1}" max="{all_headers.index(CLASSIFICATION_FIELD) + 1}" width="28" customWidth="1"/>')
    column_xml = "<cols>" + "".join(columns) + "</cols>"
    if old_cols is not None:
        xml = re.sub(r"<cols\b[^>]*>.*?</cols>", lambda match: column_xml, xml, count=1, flags=re.S)
    else:
        xml = xml.replace("<sheetData>", column_xml + "<sheetData>", 1)
    for field in DESCRIPTIVE_SCOPE_FIELDS:
        column = get_column_letter(all_headers.index(field) + 1)
        pattern = r'(<c\b[^>]*\br="' + column + r'([2-9]\d*|1\d+)"[^>]*)(>)'
        xml = re.sub(pattern, lambda match: re.sub(r' s="[^"]*"', "", match[1])
                     + (f' s="{locked_style}"' if locked_style else "") + match[3], xml)
    # Replace only this sheet's standard validation container; extensions stay byte-for-byte.
    validations = root.find("{" + namespace + "}dataValidations")
    kept = []
    for validation in validations if validations is not None else ():
        formula = validation.find("{" + namespace + "}formula1")
        if formula is not None and any(value in (formula.text or "") for value in ("multi_block", "multi_level", "block_local")):
            continue
        kept.append(ElementTree.tostring(validation, encoding="unicode").replace("ns0:", "").replace(":ns0", ""))
    kept.append(f'<dataValidation type="list" errorStyle="stop" showErrorMessage="1" showDropDown="0" allowBlank="0" '
                f'sqref="{classification_column}2:{classification_column}{max(last_row, 2)}">'
                '<formula1>"' + ",".join(DESCRIPTIVE_SCOPES) + '"</formula1></dataValidation>')
    container = f'<dataValidations count="{len(kept)}">' + "".join(kept) + "</dataValidations>"
    if validations is not None:
        xml = re.sub(r"<dataValidations\b[^>]*>.*?</dataValidations>", lambda match: container, xml, count=1, flags=re.S)
    else:
        boundary = next(value for value in ("<pageMargins", "<pageSetup", "<headerFooter", "<extLst", "</worksheet>") if value in xml)
        xml = xml.replace(boundary, container + boundary, 1)
    new_number = max([int(match.group(1)) for name in archive.namelist()
                      if (match := re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", name))] + [0]) + 1
    new_member = f"xl/worksheets/sheet{new_number}.xml"
    relation_id = "rId" + str(max([int(value.get("Id")[3:]) for value in links
                                 if re.fullmatch(r"rId\d+", value.get("Id", ""))] + [0]) + 1)
    sheet_id = max(int(value.get("sheetId")) for value in sheets) + 1
    book_xml = book_xml.replace("</sheets>", f'<sheet xmlns:r="{relations}" name="{DESTINATIONS_SHEET}" sheetId="{sheet_id}" r:id="{relation_id}"/></sheets>', 1)
    links_xml = links_xml.replace("</Relationships>",
                                  f'<Relationship Id="{relation_id}" Type="{relations}/worksheet" Target="/{new_member}"/></Relationships>', 1)
    types = archive.read("[Content_Types].xml").decode("utf-8")
    types = types.replace("</Types>", f'<Override PartName="/{new_member}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>', 1)
    updates = {
        member: _update_mapped_block_dropdown(_simplify_descriptive_columns(xml, all_headers), all_headers, last_row, catalogue),
        "xl/workbook.xml": book_xml, "xl/_rels/workbook.xml.rels": links_xml,
        "[Content_Types].xml": types,
        new_member: _destination_sheet_xml(destination_rows, edit_style),
    }
    for value in updates.values():
        ElementTree.fromstring(value)
    return {name: value.encode("utf-8") for name, value in updates.items()}


def upgrade_descriptive_review_fields(
    workbook_path: Path, draft: dict, profile: dict, *, backup_path: Path, prepare_proposals: bool = False,
) -> bool:
    """Add two-category review and explicit destination rows without expanding authority."""
    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close Excel before preparing shared destinations.")
    before = workbook_path.read_bytes()
    before_review = reviewed_descriptive_context(
        workbook_path, draft, profile, for_proposals=True, for_refresh=True,
    )
    if before_review is None:
        raise ValueError("The architecture draft has no descriptive review context.")
    if workbook_path.read_bytes() != before:
        raise ValueError("Workbook changed during review readback; no changes installed.")
    workbook = load_workbook(workbook_path, data_only=False)
    try:
        had_destinations = DESTINATIONS_SHEET in workbook.sheetnames
        catalogue = _review_catalogue(workbook)
        grouped = _read_destination_rows(workbook, {record["record_id"]: record for record in before_review["records"]}) \
            if had_destinations else {}
        existing = [row for rows in grouped.values() for row in rows]
    finally:
        workbook.close()
    baselines = [*draft.get("governed_source_context", {}).get("records", []),
                 *profile.get("governed_source_context", {}).get("records", [])]
    if prepare_proposals:
        destination_rows = refresh_destination_proposals(
            before_review["records"], existing, profile, catalogue, baselines)
    elif existing and "review_decision" in existing[0]:
        destination_rows = existing
    else:
        destination_rows = [row for record in before_review["records"]
                            for row in legacy_destination_rows(record, before_review["records"], profile, catalogue, baselines)]
    with zipfile.ZipFile(workbook_path) as archive:
        updates = _structured_review_updates(archive, before_review, profile, catalogue, destination_rows)
        for name in archive.namelist():
            tag = "workbookProtection" if name == "xl/workbook.xml" else "sheetProtection"
            if name != "xl/workbook.xml" and not (name.startswith("xl/worksheets/") and name.endswith(".xml")):
                continue
            original = archive.read(name)
            xml = updates.get(name, original).decode("utf-8")
            xml = re.sub(r"<(?:\w+:)?" + tag + r"\b[^>]*(?:/>|>.*?</(?:\w+:)?" + tag + r">)",
                         "", xml, flags=re.S)
            if xml.encode("utf-8") != original:
                updates[name] = xml.encode("utf-8")
        updates.update(_review_color_package_updates(archive, updates))
        if not updates:
            return False
        with NamedTemporaryFile(suffix=".xlsx", dir=workbook_path.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
        try:
            with zipfile.ZipFile(temporary_path, "w", compression=zipfile.ZIP_DEFLATED) as output:
                for info in archive.infolist():
                    output.writestr(info, updates.get(info.filename, archive.read(info.filename)))
                for name, value in updates.items():
                    if name not in archive.namelist():
                        output.writestr(name, value)
            after_review = reviewed_descriptive_context(
                temporary_path, draft, profile, for_proposals=True, for_refresh=True,
            )
            _assert_approved_review_rows_unchanged(workbook_path, temporary_path)
            def review_content(context):
                return [dict((key, value) for key, value in record.items() if key not in DESCRIPTIVE_SCOPE_FIELDS)
                        for record in context["records"]]
            if (review_content(after_review) != review_content(before_review) if prepare_proposals
                    else after_review != before_review):
                raise ValueError("Review-field upgrade changed existing candidates or decisions.")
            if workbook_path.with_name("~$" + workbook_path.name).exists() or workbook_path.read_bytes() != before:
                raise ValueError("Workbook changed or opened during preparation; no changes installed.")
            if backup_path.exists():
                raise ValueError("Review backup already exists; choose a new backup path.")
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(workbook_path, backup_path)
            if workbook_path.read_bytes() != before:
                raise ValueError("Workbook changed during backup; no changes installed.")
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            temporary_path.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary_path, workbook_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return True


def prepare_shared_destinations(workbook_path: Path, draft: dict, profile: dict, *, backup_path: Path) -> dict:
    profile = architecture_review_profile(draft, profile, workbook_path=workbook_path)
    changed = upgrade_descriptive_review_fields(
        workbook_path, draft, profile, backup_path=backup_path, prepare_proposals=True)
    workbook = load_workbook(workbook_path, data_only=False)
    try:
        catalogue = _review_catalogue(workbook)
        grouped = _read_destination_rows(
            workbook, {record["record_id"]: record for record in draft["governed_source_context"]["records"]})
        rows = [row for values in grouped.values() for row in values]
        sheet = workbook[DESTINATIONS_SHEET]
        headers = [str(cell.value or "").strip() for cell in sheet[1]]
        pending_review_cells = []
        blocked_review_cells = []
        if "review_decision" in headers:
            decision_column = headers.index("review_decision") + 1
            for row_number in range(2, sheet.max_row + 1):
                row_values = {
                    field: sheet.cell(row=row_number, column=index + 1).value
                    for index, field in enumerate(headers)
                }
                if not any(value not in (None, "") for value in row_values.values()):
                    continue
                decision = str(row_values.get("review_decision") or "").strip()
                review_cell = {
                    "cell": sheet.cell(row=row_number, column=decision_column).coordinate,
                    "decision": decision,
                    "record_id": str(row_values.get("record_id") or ""),
                    "use_id": str(row_values.get("use_id") or ""),
                    "document": str(row_values.get("document") or ""),
                    "block": str(row_values.get("block") or ""),
                    "support_status": str(row_values.get("support_status") or ""),
                }
                if decision not in {"approved", "rejected"}:
                    pending_review_cells.append(review_cell)
                if review_cell["support_status"] != "ready":
                    blocked_review_cells.append(review_cell)
    finally:
        workbook.close()
    return {
        "changed": changed, "destinations": len(rows),
        "pending": sum(row.get("review_decision") == "pending" for row in rows),
        "blocked": sum(row.get("support_status") != "ready" for row in rows),
        "pending_review_cells": pending_review_cells,
        "blocked_review_cells": blocked_review_cells,
        "catalogue_profile_gaps": [name for name in catalogue
                                   if name not in LEVEL_CHOICES and name not in profile.get("block_defs", {})],
    }


EDITABLE_FIELDS = {
    "approved_classification",
    "review_decision",
    "approved_block",
    "allocation_class",
    "owning_target",
    "allocation_rationale",
    "lineage_mode",
    "source_origin_req_ids",
    "hierarchy_parent_req_ids",
    "lineage_candidate_parent_req_ids",
    "owning_domain",
    "reviewer_notes",
}
ALLOWED_REVIEW_DECISIONS = {
    "approved",
    "reassigned",
    "rejected",
    "pending_review",
    "needs_clarification",
}


def _row_is_valid(record: dict[str, str]) -> bool:
    allocation_targets = {
        "system_level": "srs",
        "top_digital_architecture": "drs",
        "top_analog_architecture": "ars",
        "block_local_digital": "digital ipos",
        "block_local_analog": "analog ipos",
        "descriptive_only": "none",
    }
    classification = (record.get("approved_classification") or "").strip().casefold()
    block = (record.get("approved_block") or "").strip()
    allocation_class = (record.get("allocation_class") or "").strip().casefold()
    owning_target = (record.get("owning_target") or "").strip().casefold()
    rationale = (record.get("allocation_rationale") or "").strip()
    lineage_mode = (record.get("lineage_mode") or "").strip()
    source_origin_req_ids = (record.get("source_origin_req_ids") or "").strip()
    hierarchy_parent_req_ids = (record.get("hierarchy_parent_req_ids") or "").strip()
    top_digital_without_block = allocation_class == "top_digital_architecture" and classification == "digital"
    if classification not in {"analog", "digital", "system"} or (not block and not top_digital_without_block):
        return False
    if allocation_class not in allocation_targets or owning_target != allocation_targets[allocation_class]:
        return False
    if not rationale or rationale.startswith("REVIEW_REQUIRED:") or not lineage_mode or not source_origin_req_ids:
        return False
    if allocation_class in {"block_local_digital", "block_local_analog"} and lineage_mode in {"normal_hierarchical", "split_lineage"} and not hierarchy_parent_req_ids:
        return False
    return not (block.casefold() in {"system", "digital", "analog"} and block.casefold() != classification)


def _explicit_parent_candidates(record: dict[str, str], approved_ids: set[str]) -> list[str]:
    """Return only explicit approved requirement IDs from Covers references."""
    statement = record.get("requirement_statement") or ""
    candidates = {
        candidate.strip()
        for covered in re.findall(r"\[\s*Covers\s*:\s*([^\]]+)\]", statement, flags=re.IGNORECASE)
        for candidate in re.split(r"[,;\s]+", covered)
        if candidate.strip() in approved_ids
        and candidate.strip() != (record.get("requirement_id") or "").strip()
    }
    return sorted(candidates)


def _restore_mapping_validations(workbook, worksheet, headers: list[str]) -> None:
    choices = workbook["Approved Block Choices"] if "Approved Block Choices" in workbook.sheetnames else None
    if choices is None:
        raise ValueError("Mapping workbook is missing the Approved Block Choices sheet.")

    worksheet.data_validations.dataValidation = []
    choice_ranges = {
        "approved_block": "A",
        "approved_classification": "B",
        "allocation_class": "C",
        "owning_target": "D",
        "allocation_rationale": "E",
        "lineage_mode": "F",
        "review_decision": "G",
    }
    for field_name, choice_column in choice_ranges.items():
        if field_name not in headers:
            continue
        values = [
            choices.cell(row=row_number, column=ord(choice_column) - ord("A") + 1).value
            for row_number in range(2, choices.max_row + 1)
            if choices.cell(row=row_number, column=ord(choice_column) - ord("A") + 1).value not in (None, "")
        ]
        if not values:
            continue
        field_column = get_column_letter(headers.index(field_name) + 1)
        last_choice_row = len(values) + 1
        validation = DataValidation(
            type="list",
            formula1=f"'Approved Block Choices'!${choice_column}$2:${choice_column}${last_choice_row}",
            allow_blank=field_name == "approved_block",
        )
        validation.errorTitle = f"Invalid {field_name}"
        validation.error = "Choose a value from the drop-down list."
        validation.errorStyle = "stop"
        validation.promptTitle = field_name.replace("_", " ").title()
        validation.prompt = "Choose a value from the approved review choices."
        validation.showErrorMessage = True
        validation.showInputMessage = True
        worksheet.add_data_validation(validation)
        validation.add(f"{field_column}2:{field_column}{worksheet.max_row}")


REVIEW_TEXT_FIELDS = ("requirement_statement", "generated_block_paragraph_preview")


def _check_mapping_review_text(
    csv_rows: Iterable[Mapping[str, object]],
    workbook_rows: Iterable[Mapping[str, object]],
    baseline_rows: Iterable[Mapping[str, object]] | None,
) -> None:
    def text_by_id(rows: Iterable[Mapping[str, object]], label: str) -> dict[str, Mapping[str, object]]:
        indexed = {}
        for row in rows:
            requirement_id = str(row.get("requirement_id") or "").strip()
            if not requirement_id or requirement_id in indexed:
                raise ValueError(f"{label}: missing or duplicate requirement_id {requirement_id!r}.")
            indexed[requirement_id] = row
        return indexed

    csv_by_id = text_by_id(csv_rows, "Review CSV")
    for label, rows in (
        (ARCHITECTURE_SHEET, workbook_rows),
        ("Review Baseline", baseline_rows),
    ):
        if rows is None:
            continue
        sheet_by_id = text_by_id(rows, label)
        for requirement_id, row in sheet_by_id.items():
            if requirement_id not in csv_by_id:
                raise ValueError(f"{label} contains unknown requirement_id: {requirement_id}.")
            for field in REVIEW_TEXT_FIELDS:
                expected_row = csv_by_id[requirement_id]
                if field not in expected_row and field not in row:
                    continue
                expected = str(expected_row.get(field) or "")
                actual = str(row.get(field) or "")
                if field not in expected_row or field not in row or actual != expected:
                    truncated = bool(actual or expected) and (
                        actual.startswith(expected) or expected.startswith(actual)
                    ) and actual != expected
                    reason = "possible truncation" if truncated else "text mismatch"
                    raise ValueError(
                        f"{label} vs Review CSV: {reason} for {requirement_id}, {field} "
                        f"(XLSX: {len(actual)} chars, CSV: {len(expected)} chars). "
                        "Restore the generated text before synchronizing review decisions."
                    )
        if label == "Review Baseline":
            missing = sorted(csv_by_id.keys() - sheet_by_id.keys())
            if missing:
                raise ValueError(f"{label} is missing requirement IDs: {', '.join(missing[:10])}.")


def _review_text_records(rows):
    headers = next(rows, ())
    return [dict(zip(headers, row)) for row in rows if any(value is not None for value in row)]


def _check_review_workbook_text(workbook, csv_rows, rows) -> None:
    baseline_rows = (
        _review_text_records(iter(workbook["Review Baseline"].values))
        if "Review Baseline" in workbook.sheetnames else None
    )
    _check_mapping_review_text(csv_rows, _review_text_records(iter(rows)), baseline_rows)


def sync_mapping_workbook_to_csv(workbook_path: Path, csv_path: Path) -> int:
    """Import the user-edited workbook into the tool-managed CSV."""
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        baseline_records = list(reader)
    if not fieldnames or "requirement_id" not in fieldnames:
        raise ValueError("Mapping review CSV is missing the requirement_id column.")

    workbook = load_workbook(workbook_path, data_only=False)
    try:
        worksheet = workbook["Architecture Mapping Review"]
        rows = list(worksheet.iter_rows(values_only=True))
        _check_review_workbook_text(workbook, baseline_records, rows)
    finally:
        workbook.close()
    if not rows:
        raise ValueError("Mapping review workbook is empty.")
    headers = [str(value or "").strip() for value in rows[0]]
    missing_immutable_fields = fieldnames[len(headers):] if fieldnames[:len(headers)] == headers else []
    if headers != fieldnames and missing_immutable_fields != ["source_table_metadata_json"]:
        raise ValueError("Mapping review workbook columns do not match the generated CSV.")
    if "review_decision" not in headers:
        raise ValueError("Mapping review workbook is missing the review_decision column.")

    baseline_by_id = {(record.get("requirement_id") or "").strip(): record for record in baseline_records}
    workbook_by_id: dict[str, dict[str, str]] = {}
    workbook_row_by_id: dict[str, int] = {}
    for row_number, row in enumerate(rows[1:], start=2):
        values = ["" if value is None else str(value).strip() for value in row]
        if not any(values):
            continue
        record = dict(zip(headers, values))
        for field in REVIEW_TEXT_FIELDS:
            if field in headers:
                record[field] = str(row[headers.index(field)] or "")
        requirement_id = record.get("requirement_id", "").strip()
        if not requirement_id:
            raise ValueError("Mapping review workbook contains a row without requirement_id.")
        if requirement_id in workbook_by_id:
            raise ValueError(f"Mapping review workbook duplicates requirement_id: {requirement_id}")
        if requirement_id not in baseline_by_id:
            raise ValueError(f"Mapping review workbook contains unknown requirement_id: {requirement_id}")
        for field in missing_immutable_fields:
            record[field] = baseline_by_id[requirement_id].get(field, "")
        workbook_by_id[requirement_id] = record
        workbook_row_by_id[requirement_id] = row_number
    missing = sorted(set(baseline_by_id) - set(workbook_by_id))
    if missing:
        raise ValueError("Mapping review workbook is missing requirement IDs: " + ", ".join(missing[:10]))

    synchronized: list[dict[str, str]] = []
    for baseline in baseline_records:
        requirement_id = (baseline.get("requirement_id") or "").strip()
        record = workbook_by_id[requirement_id]
        workbook_decision = (record.get("review_decision") or "").strip()
        if not workbook_decision:
            cell = f"{get_column_letter(headers.index('review_decision') + 1)}{workbook_row_by_id[requirement_id]}"
            raise ValueError(
                f"Architecture Mapping Review!{cell} (review_decision) is blank; "
                "choose an explicit review decision before synchronization."
            )
        record["review_decision"] = workbook_decision
        if record["review_decision"].casefold() not in ALLOWED_REVIEW_DECISIONS:
            raise ValueError(
                f"Unsupported review_decision for {requirement_id}: {record['review_decision']}"
            )
        workbook_by_id[requirement_id]["review_decision"] = record["review_decision"]
        approved_ids = {
            candidate_id
            for candidate_id, candidate in baseline_by_id.items()
            if (candidate.get("review_decision") or "").strip().casefold() in {"approved", "reassigned"}
        }
        candidates = _explicit_parent_candidates(record, approved_ids)
        if "lineage_candidate_parent_req_ids" in fieldnames:
            record["lineage_candidate_parent_req_ids"] = ";".join(candidates)
        if (
            not (record.get("hierarchy_parent_req_ids") or "").strip()
            and requires_hierarchy_parent(
                (record.get("allocation_class") or "").strip(),
                (record.get("lineage_mode") or "").strip(),
            )
            and len(candidates) == 1
            and record["review_decision"].casefold() in {"approved", "reassigned"}
        ):
            record["hierarchy_parent_req_ids"] = candidates[0]
        synchronized.append(record)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=csv_path.parent,
        prefix=csv_path.name + ".", suffix=".tmp", delete=False,
    ) as temporary:
        writer = csv.DictWriter(temporary, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(synchronized)
        temporary_path = Path(temporary.name)
    temporary_path.replace(csv_path)

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        persisted = {(row.get("requirement_id") or "").strip(): row for row in csv.DictReader(handle)}
    synchronized_by_id = {
        (record.get("requirement_id") or "").strip(): record for record in synchronized
    }
    mismatched = [
        requirement_id for requirement_id, record in workbook_by_id.items()
        if any(
            persisted.get(requirement_id, {}).get(field, "").strip()
            != synchronized_by_id[requirement_id].get(field, "").strip()
            for field in fieldnames
        )
    ]
    if mismatched:
        raise RuntimeError("Mapping workbook synchronization did not persist approved_block values: " + ", ".join(mismatched[:10]))

    workbook = load_workbook(workbook_path, data_only=False)
    try:
        worksheet = workbook["Architecture Mapping Review"]
        headers = [str(cell.value or "").strip() for cell in worksheet[1]]
        decision_column = headers.index("review_decision") + 1
        approved_fill, pending_fill = review_color_fills()
        for row_number in range(2, worksheet.max_row + 1):
            decision = str(worksheet.cell(row_number, decision_column).value or "").strip().casefold()
            row_fill = approved_fill if decision == "approved" else pending_fill
            for column_number, field_name in enumerate(headers, start=1):
                if field_name in EDITABLE_FIELDS:
                    worksheet.cell(row_number, column_number).fill = row_fill
        _restore_mapping_validations(workbook, worksheet, headers)
        apply_architecture_review_color_rules(workbook)
        apply_descriptive_review_color_rules(workbook)
        apply_destination_review_color_rules(workbook)
        apply_other_local_review_color_rules(workbook)
        workbook.save(workbook_path)
    finally:
        workbook.close()
    return len(synchronized)


def mapping_review_pair_is_synced(workbook_path: Path, csv_path: Path) -> bool:
    if not workbook_path.exists() or not csv_path.exists():
        return False
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        csv_rows = list(reader)
    if not fieldnames or "requirement_id" not in fieldnames:
        return False

    workbook = load_workbook(workbook_path, data_only=True, read_only=True)
    try:
        if ARCHITECTURE_SHEET not in workbook.sheetnames:
            return False
        worksheet = workbook[ARCHITECTURE_SHEET]
        rows = list(worksheet.iter_rows(values_only=True))
        _check_review_workbook_text(workbook, csv_rows, rows)
    finally:
        workbook.close()
    if not rows:
        return False
    headers = [str(value or "").strip() for value in rows[0]]
    missing_immutable_fields = fieldnames[len(headers):] if fieldnames[:len(headers)] == headers else []
    if headers != fieldnames and missing_immutable_fields != ["source_table_metadata_json"]:
        return False

    csv_by_id = {
        str(row.get("requirement_id") or "").strip(): row
        for row in csv_rows
    }
    workbook_by_id = {}
    for row in rows[1:]:
        values = ["" if value is None else str(value).strip() for value in row]
        if not any(values):
            continue
        record = dict(zip(headers, values))
        requirement_id = record.get("requirement_id", "").strip()
        if not requirement_id or requirement_id in workbook_by_id:
            return False
        workbook_by_id[requirement_id] = record
    if len(csv_by_id) != len(csv_rows) or set(csv_by_id) != set(workbook_by_id):
        return False
    return all(
        str(csv_by_id[requirement_id].get(field) or "").strip() == workbook_record[field]
        for requirement_id, workbook_record in workbook_by_id.items()
        for field in headers
    )


def ensure_mapping_review_pair_synced(repo_root: Path, *, allow_incomplete: bool = False) -> dict:
    csv_path = repo_root / "artifacts" / "stage1_specs" / "architecture_mapping_preview.csv"
    workbook_path = csv_path.with_suffix(".xlsx")
    csv_exists, workbook_exists = csv_path.exists(), workbook_path.exists()
    if not csv_exists and not workbook_exists:
        return {"status": "no_pair", "rows": 0}
    if csv_exists != workbook_exists:
        if allow_incomplete:
            return {"status": "incomplete_pair_allowed", "rows": 0}
        raise ValueError(
            "Architecture Map review files are incomplete; both "
            f"{workbook_path.name} and {csv_path.name} must exist before running scripts."
        )
    lock_path = workbook_path.with_name("~$" + workbook_path.name)
    if lock_path.exists():
        raise ValueError(f"Save and close {workbook_path.name} before running scripts.")
    if mapping_review_pair_is_synced(workbook_path, csv_path):
        return {"status": "already_synced", "rows": 0}
    row_count = sync_mapping_workbook_to_csv(workbook_path, csv_path)
    if not mapping_review_pair_is_synced(workbook_path, csv_path):
        raise RuntimeError("Architecture Map XLSX-to-CSV synchronization did not converge.")
    return {"status": "synced", "rows": row_count}
