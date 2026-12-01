"""SCO-specific configuration for the reusable import engine."""


class Specifics:
    def __init__(self, engine, mapping):
        self.engine = engine
        self.TABLES = {name: config["table"] for name, config in mapping.items()}
        self.PRIMARY_KEYS = {name: ["uid"] for name in mapping}
        self.COLUMNS = {
            name: {column["target"]: column["target"] for column in config["columns"]}
            for name, config in mapping.items()
        }

    def resolve_sql_column(self, concept, target):
        return self.COLUMNS[concept][target]

    def apply_actions(self, value, actions, concept, target):
        if actions:
            raise ValueError(f"Unsupported transformations for {concept}.{target}: {actions}")
        return value

    def pk_where_expr(self, concept, pk_col):
        return pk_col

    def pk_insert_method(self, concept, pk_col):
        return None

    def process(self, concept, row):
        key = self.engine._getValueByLabel(row, self.engine.mapping[concept]["key_source"])
        if not key.strip():
            raise ValueError(f"Missing uid in {concept}")
        columns = self.engine.getColsFromConfig(concept)
        values = self.engine.getValsFromConfig(concept, row)
        self.engine.upsert(concept, [key], columns, values)
