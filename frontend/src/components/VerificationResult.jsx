import { Download } from "lucide-react";
import { useT } from "../i18n";

const OVERALL = {
  PASS: ["pass", "Passed: the label matches the reference data"],
  FAIL_OR_ALERT: ["fail", "Needs attention: see the alerts and fields below"],
  INCOMPLETE: ["unsure", "Incomplete: not enough information to decide"],
  LOW_CONFIDENCE_RETAKE: ["unsure", "Photo too unclear: please retake it"],
};

// Parameters shown without the explanatory notes under them
const NO_NOTES = new Set([
  "food_name", "unit_sale_price", "manufacturer_details", "fssai", "allergen_contains_statement", "manufacture_date",
  "ingredient_list", "country_of_origin", "quid_percentage", "storage_or_usage_instructions",
  "consumer_care_details", "additive_and_flavour_declaration", "statutory_warning",
]);

// The order in which the parameters are shown
const PARAMETERS = [
  ["food_name", "Name of the food (brand and product)"],
  ["mrp", "Maximum Retail Price (MRP)"],
  ["unit_sale_price", "Unit Sale Price (USP)"],
  ["fssai", "FSSAI logo and 14-digit licence number"],
  ["allergen_contains_statement", "Mandatory allergen statement"],
  ["manufacture_date", "Date of manufacture / packaging"],
  ["expiry_or_use_by_date", "Expiry or use by date"],
  ["batch_or_lot_number", "Lot / batch / code number"],
  ["veg_nonveg_symbol", "Veg / non-veg symbol"],
  ["net_quantity", "Net quantity"],
  ["ingredient_list", "List of ingredients"],
  ["nutrition_panel", "Nutritional information panel"],
  ["manufacturer_details", "Manufacturer and commercial identity details"],
  ["country_of_origin", "Country of origin"],
  ["quid_percentage", "Quantitative Ingredient Declaration (QUID)"],
  ["storage_or_usage_instructions", "Storage and usage instructions"],
  ["consumer_care_details", "Consumer care details"],
  ["additive_and_flavour_declaration", "Additive and flavour declaration"],
  ["statutory_warning", "Statutory warning"],
];

const allergenNames = (values) =>
  (values || []).map((item) => item.replace("peanuts_tree_nuts", "peanuts / tree nuts")).join(", ");

// One entry per parameter, built from the compliance checks and the label comparison
function buildRows(compliance, fields, t) {
  const checks = { ...compliance.fssai, ...compliance.legal_metrology };
  const rows = PARAMETERS.map(([key, heading]) => {
    const check = key === "fssai" ? checks.fssai_licence_number : checks[key];
    if (!check) return null;
    const row = { key, heading, detected: check.present, value: check.value, notes: [], problems: [] };
    if (check.note) row.notes.push(t(check.note));
    if (!check.present && check.applicable === false) row.notes.push(t("Not required for this product."));
    if (!check.present && check.applicable === null) row.notes.push(t("Whether this is required depends on the product."));
    return row;
  }).filter(Boolean);

  const row = (key) => rows.find((item) => item.key === key) || { notes: [], problems: [] };
  const compare = (key, field) => {
    const status = fields[field]?.status;
    if (status === "MISMATCH") row(key).problems.push(t("Does not match the reference"));
    if (status === "EXPIRED") row(key).problems.push(t("Expired"));
  };

  const mrp = row("mrp");
  if (!mrp.detected && fields.mrp?.ocr_value != null) Object.assign(mrp, { detected: true, value: fields.mrp.ocr_value });
  if (checks.inclusive_of_all_taxes) {
    const found = checks.inclusive_of_all_taxes.present ? "Detected" : "Not Detected";
    mrp.notes.push(`${t("Inclusive of all taxes")}: ${t(found)}`);
  }

  const fssai = row("fssai");
  if (checks.fssai_logo && !checks.fssai_logo.present) {
    fssai.detected = false;
    fssai.notes.push(t("FSSAI logo text was not read."));
  }

  const allergens = allergenNames(fields.allergens?.ocr_value);
  if (allergens) row("allergen_contains_statement").notes.push(`${t("Allergens found")}: ${allergens}`);

  compare("allergen_contains_statement", "allergens");
  compare("net_quantity", "net_content");
  compare("nutrition_panel", "sugar_per_100g");
  compare("expiry_or_use_by_date", "expiry_date");
  return rows;
}

function ParameterRow({ row, t }) {
  const value = String(row.value ?? "");
  return (
    <tr>
      <th scope="row">{t(row.heading)}</th>
      <td className="value-cell">
        <p className="field-value">{row.detected && value ? value : "---"}</p>
        {row.problems.map((problem) => (
          <strong className="field-problem" key={problem}>{problem}</strong>
        ))}
        {!NO_NOTES.has(row.key) &&
          row.notes.map((note) => (
            <small key={note}>{note}</small>
          ))}
      </td>
      <td className="status-cell">
        <span className={`badge ${row.detected ? "pass" : "fail"}`}>{t(row.detected ? "Detected" : "Not Detected")}</span>
      </td>
    </tr>
  );
}

function VerificationResult({ result, onDownload, isDownloading }) {
  const t = useT();
  const validation = result.validation || {};
  const compliance = result.compliance || {};
  const [tone, summary] = OVERALL[validation.overall_status] || ["unsure", validation.overall_status];

  return (
    <div className="verification-result" id="results">
      <h3>{t("Food Label Verification Results")}</h3>

      <div className={`verification-status ${tone}`}>{t(summary)}</div>

      {result.unreadable_photos?.length > 0 && (
        <div className="allergen-warning">
          <p>{t("Unclear photos (please retake)")}: {result.unreadable_photos.join(", ")}</p>
        </div>
      )}

      {validation.allergen_alerts?.length > 0 && (
        <div className="allergen-alert">
          <h4>{t("Critical Allergen Alerts")}</h4>
          {validation.allergen_alerts.map((alert) => (
            <p key={alert}>{alert}</p>
          ))}
        </div>
      )}

      {validation.allergen_warnings?.length > 0 && (
        <div className="allergen-warning">
          <h4>{t("Allergen Warnings")}</h4>
          {validation.allergen_warnings.map((warning) => (
            <p key={warning}>{warning}</p>
          ))}
        </div>
      )}

      {compliance.assessed === false ? (
        <p>{t(compliance.note)}</p>
      ) : (
        <>
          <table className="result-table">
            <thead>
              <tr>
                <th scope="col">{t("Parameters")}</th>
                <th scope="col">{t("Values found")}</th>
                <th scope="col">{t("Detected or not detected")}</th>
              </tr>
            </thead>
            <tbody>
              {buildRows(compliance, validation.fields || {}, t).map((row) => (
                <ParameterRow key={row.key} row={row} t={t} />
              ))}
            </tbody>
          </table>
          <p className="disclaimer">
            {t("\"Not Detected\" means not found in the photos you uploaded. This is a screening aid, not a legal compliance certificate.")}
          </p>
        </>
      )}

      <button type="button" className="primary-button" onClick={onDownload} disabled={isDownloading}>
        <Download size={16} />
        {t(isDownloading ? "Preparing..." : "Download PDF Report")}
      </button>
    </div>
  );
}

export default VerificationResult;
