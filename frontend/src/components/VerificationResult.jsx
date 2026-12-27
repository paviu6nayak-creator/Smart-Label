import { Download } from "lucide-react";

const OVERALL = {
  PASS: ["pass", "Passed: the label matches the reference data"],
  FAIL_OR_ALERT: ["fail", "Needs attention: see the alerts and fields below"],
  INCOMPLETE: ["unsure", "Incomplete: not enough information to decide"],
  LOW_CONFIDENCE_RETAKE: ["unsure", "Photo too unclear: please retake it"],
};

// Comparison results that still need saying next to "Detected"
const PROBLEMS = {
  MISMATCH: "Does not match the reference",
  EXPIRED: "Expired",
};

const NAMES = {
  mrp: "MRP",
  fssai_logo: "FSSAI logo",
  fssai_licence_number: "FSSAI licence number",
  quid_percentage: "Ingredient percentage (QUID)",
  veg_nonveg_symbol: "Veg / non-veg symbol",
};

const show = (value) => {
  if (Array.isArray(value)) {
    return value.map((item) => item.replace("peanuts_tree_nuts", "peanuts / tree nuts")).join(", ");
  }
  return String(value ?? "");
};

const title = (name) => {
  if (NAMES[name]) return NAMES[name];
  const text = name.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

function Badge({ detected }) {
  return <span className={`badge ${detected ? "pass" : "fail"}`}>{detected ? "Detected" : "Not Detected"}</span>;
}

function Declarations({ checks }) {
  const rows = Object.entries(checks || {});
  if (!rows.length) return null;

  return (
    <div className="verification-fields">
      {rows.map(([name, check]) => (
        <div className="verification-field" key={name}>
          <h4>{title(name)}</h4>
          <p>On the package: {check.value || "Nothing read"}</p>
          <Badge detected={check.present} />
          {check.note && <small>{check.note}</small>}
          {!check.present && check.applicable === false && <small>Not required for this product.</small>}
          {!check.present && check.applicable === null && <small>Whether this is required depends on the product.</small>}
        </div>
      ))}
    </div>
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

      {compliance.assessed === false ? <p>{compliance.note}</p> : <Declarations checks={compliance.fssai} />}

      <div className="verification-fields">
        {Object.entries(validation.fields || {}).map(([field, details]) => {
          const value = show(details.ocr_value);
          return (
            <div className="verification-field" key={field}>
              <h4>{title(field)}</h4>
              <p>On the package: {value || "Nothing read"}</p>
              <Badge detected={value !== ""} />
              {PROBLEMS[details.status] && <strong className="field-problem">{PROBLEMS[details.status]}</strong>}
            </div>
          );
        })}
      </div>

      {compliance.assessed !== false && (
        <>
          <Declarations checks={compliance.legal_metrology} />
          <p className="disclaimer">
            &quot;Not Detected&quot; means not found in the photos you uploaded. This is a screening aid, not a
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
