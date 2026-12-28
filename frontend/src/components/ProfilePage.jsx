import { useT } from "../i18n";

const RESULT_LABELS = {
  PASS: "Passed",
  FAIL_OR_ALERT: "Needs attention",
  INCOMPLETE: "Incomplete",
  LOW_CONFIDENCE_RETAKE: "Photo too unclear",
};

function ProfilePage({ name, email, scans, onBack, onLogout }) {
  const t = useT();
  return (
    <main className="profile-page">
      <button type="button" className="profile-button" onClick={onBack}>
        {t("Back to dashboard")}
      </button>

      <h2>{t("Profile")}</h2>

      <div className="profile-card">
        <div className="profile-avatar" aria-hidden="true">
          {name.trim().charAt(0).toUpperCase()}
        </div>
        <h3>{name}</h3>
        <p>{email}</p>
        <button type="button" className="primary-button" onClick={onLogout}>
          {t("Log out")}
        </button>
      </div>

      <div className="scan-history">
        <h3>{t("Products you scanned")}</h3>
        {scans.length ? (
          <div className="scan-table-wrap">
            <table className="scan-table">
              <thead>
                <tr>
                  <th scope="col">{t("Product")}</th>
                  <th scope="col">{t("Barcode")}</th>
                  <th scope="col">{t("Result")}</th>
                  <th scope="col">{t("Date")}</th>
                </tr>
              </thead>
              <tbody>
                {scans.map((item, index) => (
                  <tr key={`${item.scannedAt}-${index}`}>
                    <td>{item.name}</td>
                    <td>{item.barcode || "---"}</td>
                    <td>{item.status ? t(RESULT_LABELS[item.status] || item.status) : "---"}</td>
                    <td>{new Date(item.scannedAt).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>{t("No products scanned yet.")}</p>
        )}
      </div>
    </main>
  );
}

export default ProfilePage;
