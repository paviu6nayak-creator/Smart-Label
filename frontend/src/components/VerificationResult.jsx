import { Download } from "lucide-react";

const OVERALL = {
  PASS: ["pass", "Passed: the label matches the reference data"],
  FAIL_OR_ALERT: ["fail", "Needs attention: see the alerts and fields below"],
  INCOMPLETE: ["unsure", "Incomplete: not enough information to decide"],
  LOW_CONFIDENCE_RETAKE: ["unsure", "Photo too unclear: please retake it"],
};

const STATUS = {
  MATCH: "Matches the reference",
  MISMATCH: "Does not match",
  MISSING_ON_LABEL: "Not found in your photos",
  MISSING_IN_DB: "No reference to compare with",
  NOT_ON_THIS_IMAGE: "Not in these photos",
  READ_FROM_LABEL: "Read from label",
  NOT_FOUND: "Not found in your photos",
  EXPIRED: "Expired",
  NOT_EXPIRED: "Not expired",
  LOW_CONFIDENCE_RETAKE: "Retake the photo",
};

const NAMES = {
  mrp: "MRP",
  fssai_logo: "FSSAI logo",
  fssai_licence_number: "FSSAI licence number",
  quid_percentage: "Ingredient percentage (QUID)",
  veg_nonveg_symbol: "Veg / non-veg symbol",
};

const show = (value, fallback) => {
  if (Array.isArray(value)) {
    return value.map((item) => item.replace("peanuts_tree_nuts", "peanuts / tree nuts")).join(", ") || fallback;
  }
  return value ?? fallback;
};

const title = (name) => {
  if (NAMES[name]) return NAMES[name];
  const text = name.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

function checkState(check) {
  if (check.present) return ["pass", "Found"];
  if (check.applicable === false) return ["unsure", "Not required"];
  if (check.applicable === null) return ["unsure", "Depends on product"];
  return ["fail", "Not found"];
}

function Declarations({ heading, checks }) {
  const rows = Object.entries(checks || {});
  if (!rows.length) return null;
  const found = rows.filter(([, check]) => check.present).length;

  return (
    <details className="declarations" open>
      <summary>
        {heading} ({found} of {rows.length} found)
      </summary>
      <ul>
        {rows.map(([name, check]) => {
          const [tone, label] = checkState(check);
          return (
            <li key={name}>
              <div>
                <strong>{title(name)}</strong>
                {check.note && <small>{check.note}</small>}
              </div>
              <span className={`badge ${tone}`}>{label}</span>
            </li>
          );
        })}
      </ul>
    </details>
  );
}

function VerificationResult({ result, onDownload, isDownloading }) {
  const validation = result.validation || {};
  const compliance = result.compliance || {};
  const [tone, summary] = OVERALL[validation.overall_status] || ["unsure", validation.overall_status];

  return (
    <div className="verification-result">
      <h3>Food Label Verification Results</h3>

      <div className={`verification-status ${tone}`}>{summary}</div>

      {result.unreadable_photos?.length > 0 && (
        <div className="allergen-warning">
          <p>Unclear photos (please retake): {result.unreadable_photos.join(", ")}</p>
        </div>
      )}

      {validation.allergen_alerts?.length > 0 && (
        <div className="allergen-alert">
          <h4>Critical Allergen Alerts</h4>
          {validation.allergen_alerts.map((alert) => (
            <p key={alert}>{alert}</p>
          ))}
        </div>
      )}

      {validation.allergen_warnings?.length > 0 && (
        <div className="allergen-warning">
          <h4>Allergen Warnings</h4>
          {validation.allergen_warnings.map((warning) => (
            <p key={warning}>{warning}</p>
          ))}
        </div>
      )}

      <h4 className="result-heading">Field Comparison</h4>
      <div className="verification-fields">
        {Object.entries(validation.fields || {}).map(([field, details]) => (
          <div className="verification-field" key={field}>
            <h4>{title(field)}</h4>
            <strong>{STATUS[details.status] || details.status}</strong>
            <p>Label Value: {show(details.ocr_value, "Not detected")}</p>
            <p>Reference Value: {show(details.db_value, "Not available")}</p>
          </div>
        ))}
      </div>

      <h4 className="result-heading">Label Declarations</h4>
      {compliance.assessed === false ? (
        <p>{compliance.note}</p>
      ) : (
        <>
          <Declarations heading="FSSAI (2020)" checks={compliance.fssai} />
          <Declarations heading="Legal Metrology (2011)" checks={compliance.legal_metrology} />
          <p className="disclaimer">
            &quot;Not found&quot; means not found in the photos you uploaded. This is a screening aid, not a
            legal compliance certificate.
          </p>
        </>
      )}

      <button type="button" className="primary-button" onClick={onDownload} disabled={isDownloading}>
        <Download size={16} />
        {isDownloading ? "Preparing..." : "Download PDF Report"}
      </button>

      <details>
        <summary>View Complete Extracted Label Data</summary>
        <pre>{JSON.stringify(result.extracted, null, 2)}</pre>
      </details>
    </div>
  );
}

export default VerificationResult;
