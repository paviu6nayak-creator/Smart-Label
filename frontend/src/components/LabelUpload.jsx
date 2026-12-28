import { useContext, useEffect, useRef, useState } from "react";
import { Sparkles, Upload, X, Search, ArrowRight } from "lucide-react";
import { api, errorMessage } from "../api";
import VerificationResult from "./VerificationResult";
import BarcodeScanner from "./BarcodeScanner";

const MAX_PHOTOS = 8;

import { LanguageContext, textFor, useT } from "../i18n";
function LabelUpload({ onMessage, onResult }) {
  const t = useT();
  const language = useContext(LanguageContext);
  const [photos, setPhotos] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [result, setResult] = useState(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [barcode, setBarcode] = useState("");
  const [detectedBarcode, setDetectedBarcode] = useState("");
  const photosRef = useRef(photos);

  useEffect(() => {
    onResult(Boolean(result));
  }, [result, onResult]);

  useEffect(() => {
    photosRef.current = photos;
  }, [photos]);
  useEffect(() => () => photosRef.current.forEach((p) => URL.revokeObjectURL(p.url)), []);

  const addFiles = (list) => {
    const images = [...list].filter((file) => file.type.startsWith("image/"));
    if (images.length < list.length) onMessage(t("Only image files can be added."));
    else if (photos.length + images.length > MAX_PHOTOS) onMessage(t("You can add up to 8 photos."));
    else onMessage("");

    const added = images
      .slice(0, MAX_PHOTOS - photos.length)
      .map((file) => ({ file, url: URL.createObjectURL(file), id: crypto.randomUUID() }));
    if (added.length) {
      setPhotos([...photos, ...added]);
      setResult(null);
    }
  };

  const removePhoto = (photo) => {
    URL.revokeObjectURL(photo.url);
    setPhotos(photos.filter((p) => p.id !== photo.id));
    setResult(null);
  };

  const handleBarcodeChange = (value) => {
    setBarcode(value);
    // Typing is not a detection. Clear the detected value until the camera or
    // photo scanner finds a barcode.
    setDetectedBarcode("");
  };

  const handleBarcodeSubmit = (event) => {
    event.preventDefault();
    const clean = barcode.trim();
    if (!clean) {
      onMessage(t("Please enter a product barcode."));
      return;
    }
    setDetectedBarcode(clean);
  };

  const handleScanned = (code) => {
    const clean = code.trim();
    if (!clean) return;
    setBarcode(clean);
    setDetectedBarcode(clean);
  };

  const analyze = async () => {
    if (!photos.length) {
      onMessage(t("Please upload a food label image first."));
      return;
    }
    setIsAnalyzing(true);
    setResult(null);
    onMessage("");

    const formData = new FormData();
    photos.forEach((photo) => formData.append("file", photo.file));
    if (barcode.trim()) formData.append("barcode", barcode.trim());

    try {
      const response = await api.post("/verify", formData);
      setResult(response.data);
      onMessage(t("Food label analysis completed."));
    } catch (error) {
      onMessage(await errorMessage(error, "Unable to analyze the food label. Please try again."));
    } finally {
      setIsAnalyzing(false);
    }
  };

  // A manually typed value is used for lookup, but is not called a detection in
  // the results. Show a number only after scanner confirmation or OCR extraction.
  const resultBarcode = detectedBarcode || result?.extracted?.barcode || "";

  const download = async () => {
    setIsDownloading(true);
    try {
      const response = await api.post(
        "/report.pdf",
        { ...result, barcode: resultBarcode, language, translations: textFor(language) },
        { responseType: "blob" },
      );
      const url = URL.createObjectURL(response.data);
      const link = document.createElement("a");
      link.href = url;
      link.download = "smart-product-verification-report.pdf";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      onMessage(await errorMessage(error, "Unable to create the PDF report."));
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <>
      <div
        className="upload-card"
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          addFiles(e.dataTransfer.files);
        }}
      >
        <input
          type="file"
          accept="image/*"
          multiple
          id="label-upload"
          className="visually-hidden"
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = "";
          }}
        />

        <label htmlFor="label-upload" className={`upload-area ${dragging ? "dragging" : ""}`}>
          <div className="upload-icon">
            <Upload size={32} />
          </div>
          <h3>{t(photos.length ? "Add More Photos" : "Upload Your Food Label")}</h3>
          <p>
            {t("Drag your images here or")} <span>{t("browse files")}</span>
          </p>
          <small>{t("Up to 8 photos of one product. Include every side of the pack.")}</small>
        </label>

        {photos.length > 0 && (
          <div className="photo-grid">
            {photos.map((photo, index) => (
              <figure key={photo.id} className="preview-area">
                <img src={photo.url} alt={`Label ${index + 1}`} />
                <figcaption className="preview-info">
                  {index + 1}. {photo.file.name}
                </figcaption>
                <button
                  type="button"
                  className="remove-button"
                  aria-label={`${t("Remove")} ${photo.file.name}`}
                  title={t("Remove")}
                  onClick={() => removePhoto(photo)}
                >
                  <X size={16} />
                </button>
              </figure>
            ))}
          </div>
        )}

        <button type="button" className="primary-button upload-button" onClick={analyze} disabled={isAnalyzing}>
          {t(isAnalyzing ? "Analyzing..." : "Analyze Label")}
          <Sparkles size={16} />
        </button>
      </div>

      <div className="barcode-capture">
        <h3>{t("Scan barcode (optional)")}</h3>
        <p>{t("Scan or enter the barcode — it is sent together with the label photos when you analyze.")}</p>
        <form className="barcode-form" onSubmit={handleBarcodeSubmit}>
          <div className="input-wrapper">
            <Search size={16} />
            <input
              type="text"
              placeholder={t("Enter barcode number...")}
              aria-label={t("Barcode number")}
              inputMode="numeric"
              value={barcode}
              onChange={(e) => handleBarcodeChange(e.target.value)}
            />
          </div>
          <button type="submit" className="primary-button">
            {t("Use Barcode")}
            <ArrowRight size={16} />
          </button>
        </form>
        <BarcodeScanner onDetected={handleScanned} onMessage={onMessage} />
        {detectedBarcode && (
          <p className="detected-barcode" role="status">
            {t("Barcode")}: <strong>{detectedBarcode}</strong>
          </p>
        )}
      </div>

      {result && (
        <VerificationResult
          result={result}
          barcode={resultBarcode}
          onDownload={download}
          isDownloading={isDownloading}
        />
      )}
    </>
  );
}

export default LabelUpload;
