"""Entry points for an explicitly reviewed Embedded Python import in SC."""
import json
import os
from importlib.machinery import SourceFileLoader
from pathlib import Path

import iris

_HERE = Path(__file__).resolve().parent
ImportEngine = SourceFileLoader("tda_import_engine", str(_HERE / "TDA-import_engine.py")).load_module().ImportEngine
Specifics = SourceFileLoader("tda_import_specifics", str(_HERE / "TDA-importationData.py")).load_module().Specifics

IMPORT_ORDER = (
    "locations.csv", "products.csv", "suppliers.csv", "customers.csv", "carriers.csv",
    "productSupplier.csv", "BOM.csv", "productInventory.csv", "inventoryThresholds.csv",
    "demandPlan.csv", "purchaseOrders.csv", "purchaseOrderLines.csv", "supplyShipments.csv",
    "supplyShipmentLines.csv", "salesOrders.csv", "salesOrderLines.csv", "salesShipments.csv",
    "salesShipmentLines.csv", "humidityPolicies.csv", "humidityReadings.csv",
    "stockReservations.csv", "inventoryLosses.csv", "preparationCapacity.csv",
    "componentSubstitutions.csv", "shippingCosts.csv",
)


def _settings():
    csv_dir = Path(os.environ["TDA_CSV_DIR"])
    mapping_file = Path(os.environ["TDA_MAPPING_FILE"])
    log_dir = Path(os.environ["TDA_IMPORT_LOG_DIR"])
    with mapping_file.open(encoding="utf-8") as source:
        mapping = json.load(source)
    return csv_dir, mapping_file, log_dir, mapping


def validate():
    """Check every input and prepare read-only SQL projections; never import data."""
    import csv
    csv_dir, _, _, mapping = _settings()
    if set(mapping) != set(IMPORT_ORDER):
        raise ValueError("Import order and JSON mapping do not contain the same files")
    for filename in IMPORT_ORDER:
        config = mapping[filename]
        with (csv_dir / filename).open(encoding="utf-8-sig", newline="") as source:
            headers = next(csv.reader(source))
        required = [config["key_source"]] + [c["source"]["value"] for c in config["columns"]]
        missing = set(required) - set(headers)
        if missing:
            raise ValueError(f"{filename}: missing CSV headers {sorted(missing)}")
        columns = ["uid"] + [c["target"] for c in config["columns"]]
        statement = iris.cls("%SQL.Statement")._New()
        status = statement._Prepare(f"SELECT {', '.join(columns)} FROM {config['table']} WHERE 1=0")
        if not iris.system.Status.IsOK(status): # type: ignore
            raise RuntimeError(f"{filename}: {iris.system.Status.GetErrorText(status)}") # type: ignore
    return f"Validated input headers and SQL projections for {len(IMPORT_ORDER)} files"


def run_file(filename, schema_reviewed=False):
    if not schema_reviewed:
        raise RuntimeError("Review the mappings and validate them against the SC namespace before importing")
    csv_dir, mapping_file, log_dir, mapping = _settings()
    if filename not in mapping:
        raise ValueError(f"Unknown import file: {filename}")
    _run_path(filename, csv_dir / filename, mapping_file, log_dir, mapping)


def _run_path(filename, csv_path, mapping_file, log_dir, mapping, log_name=None):
    log_dir.mkdir(parents=True, exist_ok=True)
    engine = ImportEngine(None)
    specifics = Specifics(engine, mapping)
    engine.specifics = specifics
    def process(row, concept):
        specifics.process(concept, row)
    engine.run_template(str(csv_path), str(mapping_file), 1, ",", 1,
                        str(log_dir / (log_name or (filename + ".log"))), "UPSERT",
                        "DROP-EMPTY-VALUE", "DROP-EMPTY-VALUE", process, filename)


def run_received(filename, csv_path, import_id, schema_reviewed=False):
    """Import an already received file using its original name for the mapping."""
    if not schema_reviewed:
        raise RuntimeError("Review the mappings and validate them against the SC namespace before importing")
    _, mapping_file, log_dir, mapping = _settings()
    if filename not in mapping:
        raise ValueError(f"Unknown import file: {filename}")
    _run_path(filename, csv_path, mapping_file, log_dir, mapping, import_id + '.log')


def run_all(schema_reviewed=False):
    if not schema_reviewed:
        raise RuntimeError("Review the mappings and validate them against the SC namespace before importing")
    validate()
    for filename in IMPORT_ORDER:
        run_file(filename, schema_reviewed=True)
