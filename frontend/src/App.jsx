import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import {
  ScanBarcode,
  ShieldCheck,
  Leaf,
  Search,
  FileCheck,
  Activity,
  ArrowRight,
  X,
  Languages
} from "lucide-react";

import { api, errorMessage } from "./api";
import FlowLines from "./components/FlowLines";
import BarcodeScanner from "./components/BarcodeScanner";
import LabelUpload from "./components/LabelUpload";
import ProductResult from "./components/ProductResult";
import { LANGUAGES, LanguageContext, savedLanguage, saveLanguage, translator } from "./i18n";
import "./App.css";

const NAV = [
  ["home", "Dashboard"],
  ["barcode", "Barcode Scanner"],
  ["upload", "Upload Label"],
  ["results", "Verification"],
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
  const [product, setProduct] = useState(null);
  const [isSearching, setIsSearching] = useState(false);
  const [online, setOnline] = useState(null);
  const [hasResult, setHasResult] = useState(false);
  const [currentLink, setActiveLink] = useState("home");
  // Verification only exists once a label has been analyzed
  const links = NAV.filter(([id]) => id !== "results" || hasResult);
  const activeLink = links.some(([id]) => id === currentLink) ? currentLink : "upload";
  const [pill, setPill] = useState({ width: 0, left: 0 });
  const navRef = useRef(null);

  // Slide the highlight under the current link
  useLayoutEffect(() => {
    const place = () => {
      const link = navRef.current.querySelector(".active");
      setPill({ width: link.offsetWidth, left: link.offsetLeft, top: link.offsetTop });
    };
    place();
    const observer = new ResizeObserver(place);
    navRef.current.querySelectorAll("a").forEach((link) => observer.observe(link));
    return () => observer.disconnect();
  }, [activeLink, hasResult]);

  // Follow the reader down the page
  useEffect(() => {
    const spy = () => {
      const passed = NAV.filter(([id]) => {
        const target = document.getElementById(id);
        return target && target.getBoundingClientRect().top < 200;
      });
      setActiveLink(passed.length ? passed[passed.length - 1][0] : "home");
    };
    window.addEventListener("scroll", spy, { passive: true });
    return () => window.removeEventListener("scroll", spy);
  }, []);

  const goTo = (event, id) => {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!document.startViewTransition || still) return; // the link scrolls normally
    event.preventDefault();
    document.startViewTransition(() => {
      flushSync(() => setActiveLink(id));
      document.getElementById(id).scrollIntoView({ behavior: "instant" });
      window.history.replaceState(null, "", `#${id}`);
    });
  };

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

      <header className="header">
        <a className="brand" href="#home" onClick={(e) => goTo(e, "home")}>
          <Leaf size={32} />
          Smart Product Verification System
        </a>

        <nav className="navigation" ref={navRef}>
          <span className="nav-pill" style={{ width: pill.width, transform: `translate(${pill.left}px, ${pill.top || 0}px)` }} />
          {links.map(([id, label]) => (
            <a
              key={id}
              href={`#${id}`}
              className={`nav-item ${activeLink === id ? "active" : ""}`}
              aria-current={activeLink === id ? "location" : undefined}
              onClick={(e) => goTo(e, id)}
            >
              {t(label)}
            </a>
          ))}
        </nav>

        <div className="header-tools">
          <label className="language-picker">
            <span className="visually-hidden">{t("Language")}</span>
            <select value={language} onChange={(e) => changeLanguage(e.target.value)}>
              {LANGUAGES.map(([code, name]) => (
                <option key={code} value={code}>{name}</option>
              ))}
            </select>
          </label>

          <div className={`status ${online === false ? "offline" : ""}`} role="status">
            <span className="status-dot"></span>
            <span>{t(online === null ? "Checking..." : online ? "System Ready" : "Server Offline")}</span>
          </div>
        </div>
      </header>

      <main className="main-content" id="home">
        <FlowLines />

        {/* HERO SECTION */}

        <section className="hero">

          <h1>
            {t("Know What's")} {t("Inside.")}
          </h1>

          <p>{t("Scan barcodes and analyze product labels with intelligent AI technology.")}</p>

          <a href="#barcode" className="hero-button" onClick={(e) => goTo(e, "barcode")}>
            {t("Get Started")}
            <ArrowRight size={16} />
          </a>

        </section>

        {/* STATS */}

        <section className="stats-grid">

          <div className="stat-card">
            <ScanBarcode size={32} />

            <div>
              <h3>{t("Barcode")}</h3>
              <p>{t("Product Identification")}</p>
            </div>
          </div>

          <div className="stat-card">
            <ShieldCheck size={32} />

            <div>
              <h3>{t("AI Verification")}</h3>
              <p>{t("Claim Consistency")}</p>
            </div>
          </div>

          <div className="stat-card">
            <Languages size={32} />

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
          </div>

          <div className="barcode-card">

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
                  <Search size={16} />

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
  <ArrowRight size={16} />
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
          </div>

          <LabelUpload barcode={barcode} onMessage={setMessage} onResult={setHasResult} />
        </section>

        {/* FEATURES */}

        <section className="section">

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
              <X size={16} />
            </button>
          </div>
        )}

        <footer className="footer">
          <p>
            <strong>{t("Stay Safe.")}</strong> {t("Make informed choices with AI-powered label intelligence.")}
          </p>
          <p>© 2026 Smart Product Verification System.</p>
        </footer>

      </main>

    </div>
    </LanguageContext.Provider>
  );
}

export default App;
