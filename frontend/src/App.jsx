import { useEffect, useState } from "react";
import {
  ScanBarcode,
  Upload,
  ShieldCheck,
  Leaf,
  Search,
  FileCheck,
  Activity,
  ArrowRight,
  Sparkles,
  ImagePlus,
  X,
  Menu,
  Languages
} from "lucide-react";

import { api, errorMessage } from "./api";
import BarcodeScanner from "./components/BarcodeScanner";
import LabelUpload from "./components/LabelUpload";
import ProductResult from "./components/ProductResult";
import { LANGUAGES, LanguageContext, savedLanguage, saveLanguage, translator } from "./i18n";
import "./App.css";

const NAV = [
  ["#home", "Dashboard", Activity],
  ["#barcode", "Barcode Scanner", ScanBarcode],
  ["#upload", "Upload Label", Upload],
  ["#features", "Verification", FileCheck],
];

function App() {
  const [language, setLanguage] = useState(savedLanguage);
  const t = translator(language);
  const changeLanguage = (code) => {
    saveLanguage(code);
    setLanguage(code);
  };
  const [barcode, setBarcode] = useState("");
  const [message, setMessage] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [product, setProduct] = useState(null);
  const [isSearching, setIsSearching] = useState(false);
  const [online, setOnline] = useState(null);
  const [activeLink, setActiveLink] = useState("#home");

  useEffect(() => {
    const check = () =>
      api
        .get("/health", { timeout: 5000 })
        .then(() => setOnline(true))
        .catch(() => setOnline(false));
    check();
    const timer = setInterval(check, 15000);
    return () => clearInterval(timer);
  }, []);

  const searchProduct = async (code) => {
    const cleanBarcode = code.trim();

    if (!cleanBarcode) {
      setMessage(t("Please enter a product barcode."));
      return;
    }

    setIsSearching(true);
    setProduct(null);
    setMessage("");

    try {
      const { data } = await api.get(`/product/${encodeURIComponent(cleanBarcode)}`);

      if (data.status === "found") {
        setProduct(data);
      } else {
        setMessage(data.error || "Product not found. Please check the barcode.");
      }
    } catch (error) {
      setMessage(await errorMessage(error, "Unable to search for this barcode."));
    } finally {
      setIsSearching(false);
    }
  };

  const handleBarcodeSubmit = (event) => {
    event.preventDefault();
    searchProduct(barcode);
  };

  const handleScanned = (code) => {
    setBarcode(code);
    searchProduct(code);
  };

  return (
    <LanguageContext.Provider value={language}>
    <div className="app">

      {/* SIDEBAR */}

      <aside className={`sidebar ${menuOpen ? "sidebar-open" : ""}`}>

        <div className="brand">
          <div className="brand-icon">
            <Leaf size={25} />
          </div>

          <div>
            <h2>Smart Product Verification System</h2>
          </div>
        </div>

        <div className="nav-heading">{t("MENU")}</div>

        <nav className="navigation">
          {NAV.map(([href, label, Icon]) => (
            <a
              key={href}
              href={href}
              className={`nav-item ${activeLink === href ? "active" : ""}`}
              onClick={() => {
                setActiveLink(href);
                setMenuOpen(false);
              }}
            >
              <Icon size={19} />
              {t(label)}
            </a>
          ))}
        </nav>

        <label className="language-picker">
          {t("Language")}
          <select value={language} onChange={(e) => changeLanguage(e.target.value)}>
            {LANGUAGES.map(([code, name]) => (
              <option key={code} value={code}>{name}</option>
            ))}
          </select>
        </label>

        <div className="sidebar-bottom">
          <div className="help-card">
            <ShieldCheck size={25} />

            <h4>{t("Stay Safe.")}</h4>

            <p>
              {t("Make informed choices with AI-powered label intelligence.")}
            </p>
          </div>

          <p className="sidebar-footer">
            SMART PRODUCT VERIFICATION SYSTEM © 2026
          </p>
        </div>

      </aside>

      {/* MAIN CONTENT */}

      <main className="main-content" id="home">

        {/* TOP NAVBAR */}

        <header className="topbar">

          <button
            className="menu-button"
            aria-label="Open menu"
            onClick={() => setMenuOpen(!menuOpen)}
          >
            <Menu size={23} />
          </button>

          <div className="breadcrumb">
            {t("Workspace")} <span>/</span> {t("Dashboard")}
          </div>

          <div className={`topbar-right ${online === false ? "offline" : ""}`} role="status">
            <span className="status-dot"></span>
            <span>{t(online === null ? "Checking..." : online ? "System Ready" : "Server Offline")}</span>
          </div>

        </header>

        {/* HERO SECTION */}

        <section className="hero">

          <div className="hero-content">

            <div className="welcome-tag">
              <Sparkles size={15} />
              {t("YOUR AI FOOD ASSISTANT")}
            </div>

            <h1>
              {t("Know What's")}
              <span> {t("Inside.")}</span>
            </h1>

            <p>
              {t("Discover what's really in your food. Scan barcodes, analyze product labels and verify nutritional information with intelligent AI technology.")}
            </p>

            <a href="#barcode" className="hero-button">
              {t("Get Started")}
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
              <h3>{t("Barcode")}</h3>
              <p>{t("Product Identification")}</p>
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-icon blue">
              <ImagePlus size={23} />
            </div>

            <div>
              <h3>{t("OCR Analysis")}</h3>
              <p>{t("Food Label Extraction")}</p>
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-icon orange">
              <ShieldCheck size={23} />
            </div>

            <div>
              <h3>{t("AI Verification")}</h3>
              <p>{t("Claim Consistency")}</p>
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-icon green">
              <Languages size={23} />
            </div>

            <div>
              <h3>{t("Multilingual")}</h3>
              <p>{t("Works Across Languages")}</p>
            </div>
          </div>

        </section>

        {/* BARCODE SECTION */}

        <section className="section" id="barcode">

          <div className="section-heading">
            <div>
              <h2>{t("Barcode")}</h2>
              <p>{t("Enter the product barcode")}</p>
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
              <h3>{t("Scan or Enter Barcode")}</h3>

              <p>
                {t("Enter the barcode number printed on your food product packaging.")}
              </p>

              <form
                className="barcode-form"
                onSubmit={handleBarcodeSubmit}
              >

                <div className="input-wrapper">
                  <Search size={19} />

                  <input
                    type="text"
                    placeholder={t("Enter barcode number...")}
                    aria-label="Barcode number"
                    inputMode="numeric"
                    value={barcode}
                    onChange={(e) => setBarcode(e.target.value)}
                  />
                </div>

                <button
  type="submit"
  className="primary-button"
  disabled={isSearching}
>
  {t(isSearching ? "Searching..." : "Verify Product")}
  <ArrowRight size={17} />
</button>

              </form>

              <BarcodeScanner onDetected={handleScanned} onMessage={setMessage} />
            </div>

          </div>

          {product && <ProductResult product={product} />}

        </section>

        {/* IMAGE UPLOAD SECTION */}

        <section className="section" id="upload">

          <div className="section-heading">
            <div>
              <h2>{t("Analyze Food Label")}</h2>
              <p>{t("Upload a product label for intelligent analysis.")}</p>
            </div>

            <div className="heading-icon">
              <ImagePlus size={26} />
            </div>
          </div>

          <LabelUpload barcode={barcode} onMessage={setMessage} />
        </section>

        {/* FEATURES */}

        <section className="section" id="features">

          <div className="section-heading">
            <div>
              <h2>{t("Smart Verification")}</h2>
            </div>
          </div>

          <div className="features-grid">

            <div className="feature-card">
              <ShieldCheck size={27} />
              <h3>{t("Label Verification")}</h3>
              <p>
                {t("Check product information and label claim consistency.")}
              </p>
            </div>

            <div className="feature-card">
              <Activity size={27} />
              <h3>{t("Nutrition Analysis")}</h3>
              <p>
                {t("Understand nutritional values and food composition.")}
              </p>
            </div>

            <div className="feature-card">
              <FileCheck size={27} />
              <h3>{t("Detailed Reports")}</h3>
              <p>
                {t("View product verification and analysis reports.")}
              </p>
            </div>

          </div>

        </section>

        {/* MESSAGE */}

        {message && (
          <div className="message-box" role="alert">
            <span>{t(message)}</span>

            <button aria-label="Dismiss message" onClick={() => setMessage("")}>
              <X size={17} />
            </button>
          </div>
        )}

        <footer className="footer">
          <p>© 2026 Smart Product Verification System.</p>
        </footer>

      </main>

    </div>
    </LanguageContext.Provider>
  );
}

export default App;
