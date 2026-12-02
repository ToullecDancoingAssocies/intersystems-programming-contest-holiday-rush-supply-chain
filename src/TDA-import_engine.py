import csv
import json
import os
import re
from datetime import datetime
from typing import Any, Callable, Dict, List, Tuple

import iris
from importlib.machinery import SourceFileLoader
from pathlib import Path
StrUtils = SourceFileLoader('tda_commun_utils', str(Path(__file__).with_name('TDA-CommunUtils.py'))).load_module().StrUtils


class ImportEngine:
    
    CRUD_INSERTONLY = "INSERTONLY"
    CRUD_UPDATEONLY = "UPDATEONLY"
    CRUD_UPSERT     = "UPSERT"    

    IMPORT_TYPE_LABELS = {
        "papierNeuf": "TypePapierNeuf / PapierNeuf",
        "produit": "Produit",
        "produitGE": "ProduitGE",
        "process": "Process",
        "usage": "Usage",
        "produit_usage": "Association Produit / Usage",
        "produit_traitement": "Association Produit / Traitement",
        "regle_pilotage": "ReglePilotage",
        "association_prod_ge_regle_pilotage": "Association ProduitGE / ReglePilotage",
        "association_prod_ge_regle_qualite": "Association ProduitGE / RegleQualite",
        "regle_qualite": "RegleQualite",
        "poste_production": "PosteProduction"
    }
    
    def __init__(self, specifics):
        self.specifics = specifics  # instance Specifics

        # CSV settings
        self.separator = ";"
        self.numLabelLine = 1
        self.labels: Dict[str, int] = {}

        # runtime
        self.fullPathCSV = ""
        self.fullPathLogFile = ""
        self.nbrLinesOfHeaderToSkip = 0
        self.CrudMode = self.CRUD_UPSERT

        # mapping JSON (celui existant)
        self.mapping: Dict[str, Any] = {}

        # NULL modes
        self.DROP_EMPTY_ON_UPDATE = False
        self.DROP_EMPTY_ON_INSERT = False

        # LOG formatting
        self.lengthTypeCrud = 10
        self.lengthTable = 100
        self.lengthCles = 40
        self.lengthHeader = self.lengthTypeCrud + self.lengthTable + self.lengthCles + 8

    # -------------------------
    # modes NULL
    # -------------------------
    def _apply_mode_update(self, updateModeForNull: str):
        self.DROP_EMPTY_ON_UPDATE = (updateModeForNull or "").strip().upper() == "DROP-EMPTY-VALUE"

    def _apply_mode_insert(self, insertModeForNull: str):
        self.DROP_EMPTY_ON_INSERT = (insertModeForNull or "").strip().upper() == "DROP-EMPTY-VALUE"

    def _normalize_empty_to_null(self, vals: List[Any]) -> List[Any]:
        return [None if isinstance(v, str) and v.strip() == "" else v for v in vals]

    def _is_empty_value(self, v: Any) -> bool:
        return v is None or (isinstance(v, str) and v.strip() == "")

    def _filter_values(self, cols: List[str], vals: List[Any], dropEmpty: bool) -> Tuple[List[str], List[Any]]:
        if not dropEmpty:
            return cols, vals
        new_cols, new_vals = [], []
        for c, v in zip(cols, vals):
            if self._is_empty_value(v):
                continue
            new_cols.append(c)
            new_vals.append(v)
        return new_cols, new_vals

    def _filter_skipped_values(self, cols: List[str], vals: List[Any]) -> Tuple[List[str], List[Any]]:
        new_cols, new_vals = [], []
        for c, v in zip(cols, vals):
            if v is StrUtils.SKIP_VALUE:
                continue
            new_cols.append(c)
            new_vals.append(v)
        return new_cols, new_vals

    # -------------------------
    # LOG
    # -------------------------
    def _log(self, level: str, message: str):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{timestamp}]  {message}\n"
        with open(self.fullPathLogFile, "a", encoding="utf-8") as f:
            f.write(line)

    def log_info(self, msg: str): self._log("INFO", msg)
    def log_warning(self, msg: str): self._log("WARNING", msg)
    def log_error(self, msg: str): self._log("ERROR", msg)

    # -------------------------
    # CSV utils
    # -------------------------
    def _clean_value(self, val: Any) -> str:
        if val is None:
            return ""
        return re.sub(r"\s+", " ", str(val))

    def _excel_col_to_index(self, col_name: str) -> int:
        col_name = col_name.upper()
        result = 0
        for c in col_name:
            result = result * 26 + (ord(c) - ord('A') + 1)
        return result - 1

    def _getValueByLabel(self, row: List[str], label: str) -> str:
        return self._clean_value(row[self.labels[label]]) if label in self.labels else ""

    def _getValueByIndex(self, row: List[str], idx: int) -> str:
        idx -= 1
        return self._clean_value(row[idx]) if 0 <= idx < len(row) else ""

    def _getValueByColName(self, row: List[str], col: str) -> str:
        i = self._excel_col_to_index(col)
        return self._clean_value(row[i]) if 0 <= i < len(row) else ""

    def _load_labels(self):
        self.labels = {}
        with open(self.fullPathCSV, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, delimiter=self.separator)
            for i, row in enumerate(reader, start=1):
                if i == self.numLabelLine:
                    row_clean = [self._clean_value(x) for x in row]
                    self.labels = {label: idx for idx, label in enumerate(row_clean)}
                    return

    # -------------------------
    # mapping JSON existant
    # -------------------------
    def load_mapping_file(self, fullPathCSV: str, nameJSON: str):
        rootPath = os.path.dirname(fullPathCSV)
        fichier = nameJSON if os.path.isabs(nameJSON) else os.path.join(rootPath, nameJSON)
        if not os.path.isfile(fichier):
            raise FileNotFoundError(fichier)
        with open(fichier, "r", encoding="utf-8") as f:
            self.mapping = json.load(f)

    # -------------------------
    # mapping -> cols/vals
    # -------------------------
    def getColsFromConfig(self, concept: str) -> List[str]:
        cfg = self.mapping.get(concept)
        if not cfg or "columns" not in cfg:
            # Pas de section dans le JSON -> pas de colonnes à mapper
            return []

        out: List[str] = []
        for col in cfg["columns"]:
            if col.get("enabled", True) is False:
                continue
            target = col["target"]
            out.append(self.specifics.resolve_sql_column(concept, target))
        return out

    def getValsFromConfig(self, concept: str, row: List[str]) -> List[Any]:
        cfg = self.mapping.get(concept)
        if not cfg or "columns" not in cfg:
            return []

        vals: List[Any] = []
        for col in cfg["columns"]:
            if col.get("enabled", True) is False:
                continue            
            
            src = col["source"]
            t = src["type"]
            v = src["value"]

            if t == "index":
                value = self._getValueByIndex(row, v)
            elif t == "label":
                value = self._getValueByLabel(row, v)
            elif t == "colname":
                value = self._getValueByColName(row, v)
            else:
                value = ""

            source_value = value
            actions = col.get("actions", [])
            value = self.specifics.apply_actions(
                value=value,
                actions=actions,
                concept=concept,
                target=col.get("target", "")
            )

            if value is StrUtils.SKIP_VALUE:
                target = self.specifics.resolve_sql_column(concept, col["target"])
                table = self.specifics.TABLES[concept]
                self.log_info(
                    f"| SKIP | {table}.{target} | source {t}:{v} = {source_value!r} | "
                    f"actions: {', '.join(actions)} |"
                )

            vals.append(value)

        return vals

    # -------------------------
    # PK + overrides
    # -------------------------
    def _build_pk_where(self, concept: str) -> str:
        pkCols = self.specifics.PRIMARY_KEYS[concept]
        clauses = []
        for col in pkCols:
            expr = self.specifics.pk_where_expr(concept, col)
            clauses.append(f"{expr} = ?")
        return " AND ".join(clauses)
    
    def _build_where_from_cols(self, concept: str, cols: List[str]) -> str:
        return " AND ".join(
            f"{self.specifics.pk_where_expr(concept, col)} = ?"
            for col in cols
        )

    def _apply_pk_insert_overrides(self, concept: str, pkValues: List[Any]) -> List[Any]:
        pkCols = self.specifics.PRIMARY_KEYS[concept]
        if len(pkValues) != len(pkCols):
            raise RuntimeError(f"PK mismatch: columns={pkCols} values={pkValues}")
        out = list(pkValues)
        for i, colName in enumerate(pkCols):
            method_name = self.specifics.pk_insert_method(concept, colName)
            if not method_name:
                continue
            fn = getattr(self.specifics, method_name, None)
            if not callable(fn):
                raise RuntimeError(f"Missing specifics method: {method_name}")
            out[i] = fn(out[i])
        return out

    # -------------------------
    # SQL
    # -------------------------
    def _existsPrimaryKey(self, concept: str, pkValues: List[Any]) -> bool:
        table = self.specifics.TABLES[concept]
        where = self._build_pk_where(concept)
        sql = f"SELECT COUNT(1) AS TOTAL FROM {table} WHERE {where}"

        stmt = iris.cls("%SQL.Statement")._New()
        sc = stmt._Prepare(sql)
        if not iris.system.Status.IsOK(sc):
            raise RuntimeError(iris.system.Status.GetErrorText(sc))

        rs = stmt._Execute(*pkValues)
        haveVal = rs._Next()
        isAboveZero = rs._Get("TOTAL") > 0
        return bool(haveVal and isAboveZero)
    
    def exists_by_cols(self, concept: str, cols: List[str], vals: List[Any]) -> bool:
        table = self.specifics.TABLES[concept]
        sql = f"SELECT COUNT(1) AS TOTAL FROM {table} WHERE {self._build_where_from_cols(concept, cols)}"
        stmt = iris.cls("%SQL.Statement")._New()
        stmt._Prepare(sql)
        rs = stmt._Execute(*vals)
        rs._Next()
        return rs._Get("TOTAL") > 0

    def _build_update_sql(self, concept: str, cols: List[str]) -> str:
        table = self.specifics.TABLES[concept]
        setSQL = ", ".join(f"{col} = ?" for col in cols)
        whereSQL = self._build_pk_where(concept)
        return f"UPDATE {table} SET {setSQL} WHERE {whereSQL}"

    def _build_insert_sql(self, concept: str, cols: List[str]) -> str:
        table = self.specifics.TABLES[concept]
        pkCols = self.specifics.PRIMARY_KEYS[concept]
        allCols = pkCols + list(cols)
        sqlCols = ", ".join(allCols)
        placeholders = ", ".join("?" for _ in allCols)
        return f"INSERT INTO {table} ({sqlCols}) VALUES ({placeholders})"

    def _debug_param_types(self, params):
        for i, p in enumerate(params, start=1):
            self.log_info(f"PARAM {i}: type={type(p)} value={p}")

    def _sanitize_param(self, v):
        if v is None:
            return None

        if isinstance(v, (str, int, float, bytes, bool)):
            return v

        return str(v)

    def _build_update_sql_with_nulls(self, concept: str, cols: List[str], vals: List[Any]) -> Tuple[str, List[Any]]:
        """
        Construit un UPDATE où chaque None devient 'col = NULL' (sans param),
        les autres deviennent 'col = ?' (avec param).
        Retourne (sql, params_set_only).
        """
        table = self.specifics.TABLES[concept]
        whereSQL = self._build_pk_where(concept)

        set_parts: List[str] = []
        params: List[Any] = []

        for c, v in zip(cols, vals):
            if v is None:
                set_parts.append(f"{c} = NULL")
            else:
                set_parts.append(f"{c} = ?")
                params.append(v)

        setSQL = ", ".join(set_parts)
        sql = f"UPDATE {table} SET {setSQL} WHERE {whereSQL}"
        return sql, params

    def _sql_params_with_null_literals(self, concept: str, cols: List[str], vals: List[Any], pkValues: List[Any]) -> Tuple[str, List[Any]]:
        # Alias si tu veux factoriser plus tard; ici on garde simple
        sql, params_set = self._build_update_sql_with_nulls(concept, cols, vals)
        params = list(params_set) + list(pkValues)
        return sql, params
    
    def _sql_params_with_null_literals_by_cols(self, concept: str, cols: List[str], vals: List[Any], whereCols: List[str], whereVals: List[Any]):
        table = self.specifics.TABLES[concept]

        # SET clause avec NULL littéraux
        set_parts = []
        params_set = []
        for c, v in zip(cols, vals):
            if v is None:
                set_parts.append(f"{c} = NULL")
            else:
                set_parts.append(f"{c} = ?")
                params_set.append(v)

        setSQL = ", ".join(set_parts)

        # WHERE clause via pk_where_expr()
        whereSQL = self._build_where_from_cols(concept, whereCols)

        sql = f"UPDATE {table} SET {setSQL} WHERE {whereSQL}"
        params = params_set + list(whereVals)
        return sql, params

    def _execute_sql(self, sql, params):
        params = [self._sanitize_param(p) for p in params]
       
        stmt = iris.cls('%SQL.Statement')._New()
        sc = stmt._Prepare(sql)
        if not iris.system.Status.IsOK(sc):
            raise RuntimeError(iris.system.Status.GetErrorText(sc))

        result = stmt._Execute(*params)
        if result._SQLCODE < 0:
            raise RuntimeError(f"SQL error {result._SQLCODE}: {result._Message}")
        
        try:
            sqlcode = result._SQLCODE
        except Exception:
            sqlcode = None

        try:
            rowcount = result._ROWCOUNT
        except Exception:
            rowcount = None

        try:
            message = result._Message
        except Exception:
            message = ""
    
        stmtStatus = {
            "sqlcode": sqlcode,
            "rowcount": rowcount,
            "message": message
        }
        
        return stmtStatus

    def sql_update(self, concept: str, pkValues: List[Any], cols: List[str], vals: List[Any]):
        table = self.specifics.TABLES[concept]
        cols, vals = self._filter_skipped_values(cols, vals)

        if self.DROP_EMPTY_ON_UPDATE:
            cols, vals = self._filter_values(cols, vals, True)
        else:
            vals = self._normalize_empty_to_null(vals)  # "" -> None

        if not cols:
            self.log_info(
                f"| {StrUtils.fitString('NO OPERATION',self.lengthTypeCrud)} | "
                f"{StrUtils.fitString(table,self.lengthTable)} | "
                f"{StrUtils.fitString(str(pkValues),self.lengthCles)} |"
            )
            return

        sql, params = self._sql_params_with_null_literals(concept, cols, vals, pkValues)

        sqlQueryDebug = StrUtils.getComposedSqlQuery(sql, params)
        stmtStatus = self._execute_sql(sql, params)

        if stmtStatus["sqlcode"] == 0:
            self.log_info(
                f"| {StrUtils.fitString('UPDATE',self.lengthTypeCrud)} | "
                f"{StrUtils.fitString(table,self.lengthTable)} | "
                f"{StrUtils.fitString(str(pkValues),self.lengthCles)} |"
            )
        else:
            self.log_info(
                f"| {StrUtils.fitString('KO-UPDATE',self.lengthTypeCrud)} | "
                f"{StrUtils.fitString(table,self.lengthTable)} | "
                f"{StrUtils.fitString(str(pkValues),self.lengthCles)} |"
            )
            self.log_info(
                f"| {StrUtils.fitString('KO-UPDATE',self.lengthTypeCrud)} | "
                f"{stmtStatus['message']} | "
                f"{stmtStatus['sqlcode']} |"
            )
            self.log_info(
                f"| {StrUtils.fitString('SQL',self.lengthTypeCrud)} | "
                f"{sqlQueryDebug} |"
            )
            self.log_info(f"| COLONNES | {cols} |")
            self.log_info(f"| VALEURS  | {vals} |")
            self.log_info(f"| PARAMS   | {params} |")

    def sql_update_by_cols(self, concept: str, whereCols: List[str], whereVals: List[Any], cols: List[str], vals: List[Any]):
        table = self.specifics.TABLES[concept]
        cols, vals = self._filter_skipped_values(cols, vals)

        if self.DROP_EMPTY_ON_UPDATE:
            cols, vals = self._filter_values(cols, vals, True)
        else:
            vals = self._normalize_empty_to_null(vals)  # "" -> None

        if not cols:
            self.log_info(
                f"| {StrUtils.fitString('NO OPERATION',self.lengthTypeCrud)} | "
                f"{StrUtils.fitString(table,self.lengthTable)} | "
                f"{StrUtils.fitString(str(whereVals),self.lengthCles)} |"
            )
            return

        sql, params = self._sql_params_with_null_literals_by_cols(concept, cols, vals, whereCols, whereVals)

        sqlQueryDebug = StrUtils.getComposedSqlQuery(sql, params)
        stmtStatus = self._execute_sql(sql, params)

        if stmtStatus["sqlcode"] == 0:
            self.log_info(
                f"| {StrUtils.fitString('UPDATE',self.lengthTypeCrud)} | "
                f"{StrUtils.fitString(table,self.lengthTable)} | "
                f"{StrUtils.fitString(str(whereVals),self.lengthCles)} |"
            )
        else:
            self.log_info(
                f"| {StrUtils.fitString('KO-UPDATE',self.lengthTypeCrud)} | "
                f"{StrUtils.fitString(table,self.lengthTable)} | "
                f"{StrUtils.fitString(str(whereVals),self.lengthCles)} |"
            )
            self.log_info(
                f"| {StrUtils.fitString('KO-UPDATE',self.lengthTypeCrud)} | "
                f"{stmtStatus['message']} | "
                f"{stmtStatus['sqlcode']} |"
            )
            self.log_info(
                f"| {StrUtils.fitString('SQL',self.lengthTypeCrud)} | "
                f"{sqlQueryDebug} |"
            )
            self.log_info(f"| COLONNES | {cols} |")
            self.log_info(f"| VALEURS  | {vals} |")
            self.log_info(f"| PARAMS   | {params} |")


    def _build_insert_sql_with_nulls(self, concept: str, cols: List[str], vals: List[Any], pkValues: List[Any]) -> Tuple[str, List[Any]]:
        table = self.specifics.TABLES[concept]
        pkCols = self.specifics.PRIMARY_KEYS[concept]

        allCols = pkCols + list(cols)
        allVals = list(pkValues) + list(vals)

        placeholders: List[str] = []
        params: List[Any] = []

        for v in allVals:
            if v is None:
                placeholders.append("NULL")
            else:
                placeholders.append("?")
                params.append(v)

        sqlCols = ", ".join(allCols)
        sqlVals = ", ".join(placeholders)
        sql = f"INSERT INTO {table} ({sqlCols}) VALUES ({sqlVals})"
        return sql, params

    def sql_insert(self, concept: str, pkValues: List[Any], cols: List[str], vals: List[Any]):
        table = self.specifics.TABLES[concept]
        pkValues = self._apply_pk_insert_overrides(concept, pkValues)
        cols, vals = self._filter_skipped_values(cols, vals)

        if self.DROP_EMPTY_ON_INSERT:
            cols, vals = self._filter_values(cols, vals, True)
        else:
            vals = self._normalize_empty_to_null(vals)

        sql, params = self._build_insert_sql_with_nulls(concept, cols, vals, pkValues)

        sqlQueryDebug = StrUtils.getComposedSqlQuery(sql, params)
        stmtStatus = self._execute_sql(sql, params)

        if stmtStatus["sqlcode"] == 0:
            self.log_info(
                f"| {StrUtils.fitString('INSERT',self.lengthTypeCrud)} | "
                f"{StrUtils.fitString(table,self.lengthTable)} | "
                f"{StrUtils.fitString(str(pkValues),self.lengthCles)} |"
            )
        else:
            self.log_info(
                f"| {StrUtils.fitString('KO-INSERT',self.lengthTypeCrud)} | "
                f"{StrUtils.fitString(table,self.lengthTable)} | "
                f"{StrUtils.fitString(str(pkValues),self.lengthCles)} |"
            )
            self.log_info(
                f"| {StrUtils.fitString('KO-INSERT',self.lengthTypeCrud)} | "
                f"{stmtStatus['message']} | "
                f"{stmtStatus['sqlcode']} |"
            )
            self.log_info(
                f"| {StrUtils.fitString('SQL',self.lengthTypeCrud)} | "
                f"{sqlQueryDebug} |"
            )
            self.log_info(f"| COLONNES | {cols} |")
            self.log_info(f"| VALEURS  | {vals} |")
            self.log_info(f"| PARAMS   | {params} |")

    def upsert(self, concept: str, pkValues: List[Any], cols: List[str], vals: List[Any]):
        table = self.specifics.TABLES[concept]
        
        if self.CrudMode == self.CRUD_INSERTONLY :
            if self._existsPrimaryKey(concept, pkValues) :
                self.log_info(f"| {StrUtils.fitString('SKIP', self.lengthTypeCrud)} | "
                                f"{StrUtils.fitString(table, self.lengthTable)} | "
                                f"{StrUtils.fitString(str(pkValues), self.lengthCles)} |"
                )            
            else :
                self.sql_insert(concept, pkValues, cols, vals)
            return
        
        if self.CrudMode == self.CRUD_UPDATEONLY :
            if self._existsPrimaryKey(concept, pkValues) :
                self.sql_update(concept, pkValues, cols, vals)
            else :
                self.log_info(f"| {StrUtils.fitString('SKIP',self.lengthTypeCrud)} | "
                                f"{StrUtils.fitString(table,self.lengthTable)} | "
                                f"{StrUtils.fitString(str(pkValues),self.lengthCles)} |"
                )
            return        
 
        if self._existsPrimaryKey(concept, pkValues):
            self.sql_update(concept, pkValues, cols, vals)
        else:
            self.sql_insert(concept, pkValues, cols, vals)

    # -------------------------
    # validation du mapping
    # -------------------------    
    def validate_mapping_config(self, mapping, columnsDescription):
        errors = []

        for concept, cfg in (mapping or {}).items():
            columns_for_concept = columnsDescription.get(concept)
            if columns_for_concept is None:
                errors.append(f"Concept JSON inconnu dans COLUMNS: [{concept}]")
                continue

            for idx, col in enumerate(cfg.get("columns", []), start=1):
                if col.get("enabled", True) is False:
                    continue

                target = col.get("target")
                if target not in columns_for_concept:
                    errors.append(
                        f"Target JSON inconnu pour le concept [{concept}] "
                        f"a la position [{idx}]: [{target}]"
                    )

        if errors:
            raise ValueError("Mapping JSON invalide:\n" + "\n".join(errors))
    
    # -------------------------
    # template runner
    # -------------------------
    def run_template(
        self,
        fullPathCSV: str,
        nameJSON: str,
        skipHeader: int,
        separator: str,
        labelLine: int,
        logFile: str,
        CrudMode: str,
        updateModeForNull: str,
        insertModeForNull: str,
        process_callback: Callable[[List[str], str], None],
        opName: str
    ):
        now = datetime.now()    
        self.fullPathCSV = fullPathCSV
        self.nbrLinesOfHeaderToSkip = int(skipHeader)
        self.separator = separator
        self.numLabelLine = int(labelLine)
        self.fullPathLogFile = logFile
        self.CrudMode = str(CrudMode)

        if self.CrudMode not in (self.CRUD_INSERTONLY, self.CRUD_UPDATEONLY, self.CRUD_UPSERT):
            raise RuntimeError(f"Invalid CRUD mode [{self.CrudMode}]")

        self._apply_mode_update(updateModeForNull)
        self._apply_mode_insert(insertModeForNull)

        self._load_labels()
        self.load_mapping_file(fullPathCSV, nameJSON)

        self.log_info("Début intégration")
        self.log_info(f"Date d'intégration : [{now.strftime('%Y-%m-%d %H:%M:%S')}]")
        self.log_info(f"IRIS version : [{iris.system.Version.GetVersion()}]")

        self.log_info(
            "Options import : [CRUD={}; NULL INSERT={}; NULL UPDATE={}]".format(
                self.CrudMode,
                "DROP-EMPTY-VALUE" if self.DROP_EMPTY_ON_INSERT else "KEEP-EMPTY-VALUE",
                "DROP-EMPTY-VALUE" if self.DROP_EMPTY_ON_UPDATE else "KEEP-EMPTY-VALUE"
            )
        )
        importType = self.IMPORT_TYPE_LABELS.get(process_callback.__name__, process_callback.__name__)
        self.log_info(f"Type import : [{importType}]")
        self.log_info(f"Fichier source : [{self.fullPathCSV}]")

        try:
            self.validate_mapping_config(self.mapping, self.specifics.COLUMNS)
        except Exception as e:
            self.log_error(f"Mapping JSON invalide : [{e}]")
            raise

        try:
            iris.sql.exec("START TRANSACTION")

            self.log_info("")
            self.log_info("*********************")
            self.log_info("* START TRANSACTION *")
            self.log_info("*********************")
            self.log_info("")
            self.log_info(f"|{StrUtils.repeatChar('-', self.lengthHeader)}|")
            self.log_info(
                f"| {StrUtils.fitString('TYPE CRUD', self.lengthTypeCrud)} "
                f"| {StrUtils.fitString('TABLE', self.lengthTable)} "
                f"| {StrUtils.fitString('CLE(S)', self.lengthCles)} |"
            )
            self.log_info(f"|{StrUtils.repeatChar('-', self.lengthHeader)}|")

            record_count = 0
            with open(self.fullPathCSV, "r", encoding="utf-8", newline="") as f:
                reader = csv.reader(f, delimiter=self.separator)
                for i, row in enumerate(reader, start=1):
                    if i <= self.nbrLinesOfHeaderToSkip:
                        continue
                    process_callback(row, opName)
                    record_count += 1

            self.log_info(f"|{StrUtils.repeatChar('-', self.lengthHeader)}|")
            self.log_info("")
            self.log_info("**********")
            self.log_info("* COMMIT *")
            self.log_info("**********")
            iris.sql.exec("COMMIT")
            return record_count

        except Exception as e:
            iris.sql.exec("ROLLBACK")
            self.log_info("")
            self.log_info("************")
            self.log_info("* ROLLBACK *")
            self.log_info("************")
            self.log_error(f"Exception : [{e}]")
            raise

