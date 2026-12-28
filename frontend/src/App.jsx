
import { useState } from "react";
import axios from "axios";
import {
  ScanBarcode,
  Upload,
  ShieldCheck,
  Leaf,
  Search,
  FileCheck,
  Activity,
  ArrowRight,
  CheckCircle,
  Sparkles,
  ImagePlus,
  X,
  Menu
} from "lucide-react";

import "./App.css";

function App() {

  // Authentication states
  const [token, setToken] = useState(
    localStorage.getItem("smartlabel_token") || ""
  );

  const [userEmail, setUserEmail] = useState(
    localStorage.getItem("smartlabel_email") || ""
  );

  const [authMode, setAuthMode] = useState("login");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authMessage, setAuthMessage] = useState("");
  const [authLoading, setAuthLoading] = useState(false);

  // Login and Signup
  const handleAuthentication = async (event) => {
    event.preventDefault();

    setAuthLoading(true);
    setAuthMessage("");

    try {
      const endpoint =
        authMode === "login" ? "login" : "signup";

      const response = await axios.post(
        `http://127.0.0.1:8000/auth/${endpoint}`,
        {
          email: authEmail,
          password: authPassword,
        }
      );

      if (authMode === "signup") {
        setAuthMessage("Account created! Please login.");
        setAuthMode("login");
        setAuthPassword("");
      } else {
        localStorage.setItem(
          "smartlabel_token",
          response.data.access_token
        );

        localStorage.setItem("smartlabel_email", authEmail);

        setToken(response.data.access_token);
        setUserEmail(authEmail);
      }
    } catch (error) {
      setAuthMessage(
        error.response?.data?.detail ||
        "Authentication failed. Please try again."
      );
    } finally {
      setAuthLoading(false);
    }
  };

  // Logout
  const handleLogout = () => {
    localStorage.removeItem("smartlabel_token");
    localStorage.removeItem("smartlabel_email");

    setToken("");
    setUserEmail("");
    setAuthEmail("");
    setAuthPassword("");
    setAuthMessage("");
  };

  const [barcode, setBarcode] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [message, setMessage] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);

  const [product, setProduct] = useState(null);
  const [isSearching, setIsSearching] = useState(false);

  const [verificationResult, setVerificationResult] = useState(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);

  const handleFileChange = (event) => {
    const file = event.target.files[0];

    if (file) {
      if (!file.type.startsWith("image/")) {
        setMessage("Please select a valid image.");
        return;
      }

      setSelectedFile(file);
      setPreview(URL.createObjectURL(file));
      setMessage("");
    }
  };

const handleBarcodeSubmit = async (event) => {
  event.preventDefault();

  const cleanBarcode = barcode.trim();

  if (!cleanBarcode) {
    setMessage("Please enter a product barcode.");
    return;
  }

  setIsSearching(true);
  setProduct(null);
  setMessage("");

  try {
    const response = await axios.get(
      `http://127.0.0.1:8000/product/${encodeURIComponent(cleanBarcode)}`
    );

    const data = response.data;

    if (data.status === "found") {
      setProduct(data);
      setMessage("");
    } else {
      setMessage(
        data.error || "Product not found. Please check the barcode."
      );
    }
  } catch (error) {
    console.error("Barcode search error:", error);

    setMessage(
      "Unable to connect to the backend. Please check whether the Python server is running."
    );
  } finally {
    setIsSearching(false);
  }
};

  const handleUpload = async () => {
  if (!selectedFile) {
    setMessage("Please upload a food label image first.");
    return;
  }

  setIsAnalyzing(true);
  setVerificationResult(null);
  setMessage("");

  try {
    const formData = new FormData();

    formData.append("file", selectedFile);

    if (barcode.trim()) {
      formData.append("barcode", barcode.trim());
    }

    const response = await axios.post(
      "http://127.0.0.1:8000/verify",
      formData
    );

    setVerificationResult(response.data);
    setMessage("Food label analysis completed successfully!");

  } catch (error) {
    console.error("Label verification error:", error);

    setMessage(
      error.response?.data?.detail ||
      "Unable to analyze the food label. Please try again."
    );

  } finally {
    setIsAnalyzing(false);
  }
};

const handleDownloadPDF = async () => {
  if (!selectedFile) {
    setMessage("Please upload the product label again to generate its PDF report.");
    return;
  }

  try {
    const formData = new FormData();

    formData.append("file", selectedFile);

    if (barcode.trim()) {
      formData.append("barcode", barcode.trim());
    }

    const response = await axios.post(
      "http://127.0.0.1:8000/verify/report.pdf",
      formData,
      {
        responseType: "blob",
      }
    );

    const pdfBlob = new Blob([response.data], {
      type: "application/pdf",
    });

    const downloadUrl = window.URL.createObjectURL(pdfBlob);
    const link = document.createElement("a");

    link.href = downloadUrl;
    link.download = "Smart_Label_Verification_Report.pdf";

    document.body.appendChild(link);
    link.click();
    link.remove();

    window.URL.revokeObjectURL(downloadUrl);

    setMessage("PDF report downloaded successfully!");

  } catch (error) {
    console.error("PDF download error:", error);
    setMessage("Unable to generate PDF report. Please try again.");
  }
};

  const removeImage = () => {
    if (preview) URL.revokeObjectURL(preview);

    setPreview("");
    setSelectedFile(null);
    setMessage("");
  };


  // Show Login / Signup before opening dashboard
  if (!token) {
    return (
      <div className="auth-page">
        <div className="auth-card">

          <div className="auth-logo">
            <Leaf size={32} />
          </div>

          <h1>Smart Label</h1>
          <p className="auth-subtitle">
            AI-Powered Food Intelligence
          </p>

          <h2>
            {authMode === "login"
              ? "Welcome Back!"
              : "Create Your Account"}
          </h2>

          <p className="auth-description">
            {authMode === "login"
              ? "Login to continue to your dashboard."
              : "Sign up to get started with Smart Label."}
          </p>

          <form onSubmit={handleAuthentication}>

            <label>Email Address</label>
            <input
              type="email"
              placeholder="Enter your email"
              value={authEmail}
              onChange={(e) => setAuthEmail(e.target.value)}
              required
            />

            <label>Password</label>
            <input
              type="password"
              placeholder="Enter your password"
              value={authPassword}
              onChange={(e) => setAuthPassword(e.target.value)}
              minLength={8}
              required
            />

            <button
              type="submit"
              className="auth-submit"
              disabled={authLoading}
            >
              {authLoading
                ? "Please wait..."
                : authMode === "login"
                  ? "Login"
                  : "Create Account"}
            </button>

          </form>

          {authMessage && (
            <p className="auth-message">{authMessage}</p>
          )}

          <p className="auth-switch">
            {authMode === "login"
              ? "Don't have an account?"
              : "Already have an account?"}

            <button
              type="button"
              onClick={() => {
                setAuthMode(
                  authMode === "login" ? "signup" : "login"
                );
                setAuthMessage("");
              }}
            >
              {authMode === "login" ? "Sign Up" : "Login"}
            </button>
          </p>

        </div>
      </div>
    );
  }

  return (
    <div className="app">


      {/* SIDEBAR */}

      <aside className={`sidebar ${menuOpen ? "sidebar-open" : ""}`}>

        <div className="brand">
          <div className="brand-icon">
            <Leaf size={25} />
          </div>

          <div>
            <h2>Smart Label</h2>
            <span>AI FOOD INTELLIGENCE</span>
          </div>
        </div>

        <div className="nav-heading">MENU</div>

        <nav className="navigation">
          <a href="#home" className="nav-item active">
            <Activity size={19} />
            Dashboard
          </a>

          <a href="#barcode" className="nav-item">
            <ScanBarcode size={19} />
            Barcode Scanner
          </a>

          <a href="#upload" className="nav-item">
            <Upload size={19} />
            Upload Label
          </a>

          <a href="#features" className="nav-item">
            <FileCheck size={19} />
            Verification
          </a>
        </nav>

        <div className="sidebar-bottom">
          <div className="help-card">
            <ShieldCheck size={25} />

            <h4>Eat Smart. Stay Safe.</h4>

            <p>
              Make informed food choices with
              AI-powered label intelligence.
            </p>
          </div>

          <p className="sidebar-footer">
            SMART LABEL © 2026
          </p>
        </div>

      </aside>

      {/* MAIN CONTENT */}

      <main className="main-content" id="home">

        {/* TOP NAVBAR */}

        <header className="topbar">

          <button
            className="menu-button"
            onClick={() => setMenuOpen(!menuOpen)}
          >
            <Menu size={23} />
          </button>

          <div className="breadcrumb">
            Workspace <span>/</span> Dashboard
          </div>

          
<div className="topbar-right">
  <span className="status-dot"></span>
  <span>{userEmail}</span>

  <button
    onClick={handleLogout}
    className="logout-button"
  >
    Logout
  </button>
</div>

        </header>

        {/* HERO SECTION */}

        <section className="hero">

          <div className="hero-content">

            <div className="welcome-tag">
              <Sparkles size={15} />
              YOUR AI FOOD ASSISTANT
            </div>

            <h1>
              Know What's
              <span> Inside.</span>
            </h1>

            <p>
              Discover what's really in your food.
              Scan barcodes, analyze product labels
              and verify nutritional information
              with intelligent AI technology.
            </p>

            <a href="#barcode" className="hero-button">
              Get Started
              <ArrowRight size={18} />
            </a>

          </div>

          <div className="hero-visual">
            <div className="hero-circle">
              <div className="hero-leaf">
                <Leaf size={95} />
              </div>
              <div className="floating-check">
                <ShieldCheck size={30} />
              </div>
              <div className="floating-sparkle">
                <Sparkles size={25} />
              </div>
            </div>
          </div>

        </section>

        {/* STATS */}

        <section className="stats-grid">

          <div className="stat-card">
            <div className="stat-icon green">
              <ScanBarcode size={23} />
            </div>

            <div>
              <h3>Barcode</h3>
              <p>Product Identification</p>
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-icon blue">
              <ImagePlus size={23} />
            </div>

            <div>
              <h3>OCR Analysis</h3>
              <p>Food Label Extraction</p>
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-icon orange">
              <ShieldCheck size={23} />
            </div>

            <div>
              <h3>AI Verification</h3>
              <p>Claim Consistency</p>
            </div>
          </div>

        </section>

        {/* BARCODE SECTION */}

        <section className="section" id="barcode">

          <div className="section-heading">
            <div>
              <span className="section-label">STEP 01</span>
              <h2>Identify Your Product</h2>
              <p>Enter the product barcode to get started.</p>
            </div>

            <div className="heading-icon">
              <ScanBarcode size={26} />
            </div>
          </div>

          <div className="barcode-card">

            <div className="barcode-icon">
              <ScanBarcode size={32} />
            </div>

            <div className="barcode-content">
              <h3>Scan or Enter Barcode</h3>

              <p>
                Enter the barcode number printed
                on your food product packaging.
              </p>

              <form
                className="barcode-form"
                onSubmit={handleBarcodeSubmit}
              >

                <div className="input-wrapper">
                  <Search size={19} />

                  <input
                    type="text"
                    placeholder="Enter barcode number..."
                    value={barcode}
                    onChange={(e) => setBarcode(e.target.value)}
                  />
                </div>

                <button
  type="submit"
  className="primary-button"
  disabled={isSearching}
>
  {isSearching ? "Searching..." : "Verify Product"}
  <ArrowRight size={17} />
</button>

              </form>
            </div>

          </div>
                  {/* PRODUCT RESULT */}

          
{product && (
  <div className="product-result">

    <h3>{product.product_name || "Product Found"}</h3>

    <p>Brand: {product.brands || "Not available"}</p>

    <p>
      Quantity: {product.quantity ||
        `${product.quantity_amount ?? ""} ${product.quantity_unit ?? ""}`.trim() ||
        "Not available"}
    </p>

    <p>Barcode: {product.code || product.barcode || "Not available"}</p>

    <p>Database Source: {product.source || "Not available"}</p>

    <h4>Ingredients</h4>
    <p>{product.ingredients_text || product.ingredients || "Not available"}</p>

    <h4>Allergens</h4>
    <p>
      {Array.isArray(product.allergens)
        ? product.allergens.join(", ") || "Not listed"
        : product.allergens_tags || product.allergens || "Not listed"}
    </p>

    <h4>Nutrition per 100 g</h4>

    <p>Energy: {product.nutrition_per_100g?.energy_kcal ?? product.energy_kcal ?? "—"} kcal</p>
    <p>Sugar: {product.nutrition_per_100g?.sugars_g ?? product.sugars ?? "—"} g</p>
    <p>Carbohydrates: {product.nutrition_per_100g?.carbohydrates_g ?? product.carbohydrates ?? "—"} g</p>
    <p>Fat: {product.nutrition_per_100g?.fat_g ?? product.fat ?? "—"} g</p>
    <p>Protein: {product.nutrition_per_100g?.protein_g ?? product.proteins ?? "—"} g</p>
    <p>Sodium: {product.nutrition_per_100g?.sodium_g ?? product.sodium ?? "—"} g</p>

  </div>
)}

        </section>

        {/* IMAGE UPLOAD SECTION */}

        <section className="section" id="upload">

          <div className="section-heading">
            <div>
              <span className="section-label">STEP 02</span>
              <h2>Analyze Food Label</h2>
              <p>Upload a product label for intelligent analysis.</p>
            </div>

            <div className="heading-icon">
              <ImagePlus size={26} />
            </div>
          </div>

          <div className="upload-card">

            <input
              type="file"
              accept="image/*"
              id="label-upload"
              hidden
              onChange={handleFileChange}
            />

            {!preview ? (

              <label
                htmlFor="label-upload"
                className="upload-area"
              >

                <div className="upload-icon">
                  <Upload size={32} />
                </div>

                <h3>Upload Your Food Label</h3>

                <p>
                  Drag your image here or
                  <span> browse files</span>
                </p>

                <small>PNG, JPG or JPEG supported</small>

              </label>

            ) : (

              <div className="preview-area">

                <img src={preview} alt="Food label preview" />

                <div className="preview-info">
                  <CheckCircle size={20} />
                  <span>{selectedFile.name}</span>
                </div>

                <button
                  className="remove-button"
                  onClick={removeImage}
                >
                  <X size={18} />
                  Remove image
                </button>

              </div>

            )}

            <button
  className="primary-button upload-button"
  onClick={handleUpload}
  disabled={isAnalyzing}
>
  {isAnalyzing ? "Analyzing..." : "Analyze Label"}
  <Sparkles size={17} />
</button>

          </div>
          {/* VERIFICATION RESULTS */}

          {verificationResult && (
            <div className="verification-result">

              <h3>Food Label Verification Results</h3>

              <div className="verification-status">
                Status: {verificationResult.validation?.overall_status}
              </div>

              <p>
                OCR Lines Detected: {verificationResult.ocr_line_count}
              </p>

              <p>
                Processing Route: {verificationResult.route || "Not available"}
              </p>

              <h4>Field Comparison</h4>

              <div className="verification-fields">

                {Object.entries(
                  verificationResult.validation?.fields || {}
                ).map(([field, details]) => (

                  <div className="verification-field" key={field}>

                    <h4>{field.replaceAll("_", " ")}</h4>

                    <strong>Status: {details.status}</strong>

                    <p>
                      Label Value: {
                        Array.isArray(details.ocr_value)
                          ? details.ocr_value.join(", ")
                          : details.ocr_value ?? "Not detected"
                      }
                    </p>

                    <p>
                      Reference Value: {
                        Array.isArray(details.db_value)
                          ? details.db_value.join(", ")
                          : details.db_value ?? "Not available"
                      }
                    </p>

                  </div>

                ))}

              </div>

              {verificationResult.validation?.allergen_alerts?.length > 0 && (
                <div className="allergen-alert">
                  <h4>Critical Allergen Alerts</h4>

                  {verificationResult.validation.allergen_alerts.map(
                    (alert, index) => (
                      <p key={index}>{alert}</p>
                    )
                  )}
                </div>
              )}

              {verificationResult.validation?.allergen_warnings?.length > 0 && (
                <div className="allergen-warning">
                  <h4>Allergen Warnings</h4>

                  {verificationResult.validation.allergen_warnings.map(
                    (warning, index) => (
                      <p key={index}>{warning}</p>
                    )
                  )}
                </div>
              )}

              <details>
                <summary>View Complete Extracted Label Data</summary>

                <pre>
                  {JSON.stringify(
                    verificationResult.extracted,
                    null,
                    2
                  )}
                </pre>
              </details>
<button
  className="primary-button"
  onClick={handleDownloadPDF}
  style={{ marginTop: "20px" }}
>
  <FileCheck size={18} />
  Download Final PDF Report
</button>
            </div>
          )}
        </section>

        {/* FEATURES */}

        <section className="section" id="features">

          <div className="section-heading">
            <div>
              <span className="section-label">STEP 03</span>
              <h2>Smart Verification</h2>
              <p>Understand your food with intelligent analysis.</p>
            </div>
          </div>

          <div className="features-grid">

            <div className="feature-card">
              <ShieldCheck size={27} />
              <h3>Label Verification</h3>
              <p>
                Check product information
                and label claim consistency.
              </p>
            </div>

            <div className="feature-card">
              <Activity size={27} />
              <h3>Nutrition Analysis</h3>
              <p>
                Understand nutritional values
                and food composition.
              </p>
            </div>

            <div className="feature-card">
              <FileCheck size={27} />
              <h3>Detailed Reports</h3>
              <p>
                View product verification
                and analysis reports.
              </p>
            </div>

          </div>

        </section>

        {/* MESSAGE */}

        {message && (
          <div className="message-box">
            <span>{message}</span>

            <button onClick={() => setMessage("")}>
              <X size={17} />
            </button>
          </div>
        )}

        <footer className="footer">
          <p>© 2026 Smart Label. AI-Powered Food Intelligence.</p>
          <span>Eat Smart. Live Healthy.</span>
        </footer>

      </main>

    </div>
  );
}

export default App;
