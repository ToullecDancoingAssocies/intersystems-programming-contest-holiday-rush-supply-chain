"""SCO-specific configuration for the reusable import engine."""
from importlib.machinery import SourceFileLoader
from datetime import date
from pathlib import Path

StrUtils = SourceFileLoader('tda_commun_utils', str(Path(__file__).with_name('TDA-CommunUtils.py'))).load_module().StrUtils


class Specifics:
    def __init__(self, engine, mapping):
        self.engine = engine
        self.TABLES = {name: config["table"] for name, config in mapping.items()}
        self.PRIMARY_KEYS = {name: [config.get("key_target", "uid")] for name, config in mapping.items()}
        self.COLUMNS = {
            name: {column["target"]: column["target"] for column in config["columns"]}
            for name, config in mapping.items()
        }

    def resolve_sql_column(self, concept, target):
        return self.COLUMNS[concept][target]

    def apply_actions(self, value, actions, concept, target):
        for action in actions:
            if action == 'iris_date':
                try:
                    value = (date.fromisoformat(str(value)) - date(1840, 12, 31)).days
                except ValueError as exc:
                    raise ValueError(f'Invalid ISO date for {concept}.{target}') from exc
                continue
            if action == 'yes_no_to_bit':
                value = StrUtils.convertYesNoToBit(value)
                continue
            if action != 'unit_id':
                raise ValueError(f"Unsupported transformation for {concept}.{target}: {action}")
            import iris
            code = str(value).strip().upper()
            code = {'DAYS': 'DAY', 'PERCENTAGE': 'PERCENT'}.get(code, code)
            statement = iris.cls('%SQL.Statement')._New()
            status = statement._Prepare('SELECT ID FROM SC_Data.UnitOfMeasure WHERE Code = ?')
            if not iris.system.Status.IsOK(status):
                raise RuntimeError(iris.system.Status.GetErrorText(status))
            result = statement._Execute(code)
            if result._SQLCODE < 0:
                raise RuntimeError(f"Unit lookup SQL error {result._SQLCODE}: {result._Message}")
            if not result._Next():
                raise ValueError(f"Unknown unit of measure {value!r} in {concept}")
            value = result._Get('ID')
        return value

    def pk_where_expr(self, concept, pk_col):
        return pk_col

    def pk_insert_method(self, concept, pk_col):
        return None

    def process(self, concept, row):
        key = self.engine._getValueByLabel(row, self.engine.mapping[concept]["key_source"])
        if not key.strip():
            raise ValueError(f"Missing {self.engine.mapping[concept]['key_source']} in {concept}")
        columns = self.engine.getColsFromConfig(concept)
        values = self.engine.getValsFromConfig(concept, row)
        self.engine.upsert(concept, [key], columns, values)
