import { useContext, useEffect, useRef, useState } from "react";
import { Sparkles, Upload, X } from "lucide-react";
import { api, errorMessage } from "../api";
import VerificationResult from "./VerificationResult";

const MAX_PHOTOS = 8;

import { LanguageContext, textFor, useT } from "../i18n";

// Reads the barcode bars from the label photos, so no separate barcode step is needed
async function barcodeFromPhotos(photos) {
  try {
    const { BrowserMultiFormatReader } = await import("@zxing/browser");
    const reader = new BrowserMultiFormatReader();
    for (const photo of photos) {
      try {
        const text = (await reader.decodeFromImageUrl(photo.url)).getText();
        if (/^\d{8,14}$/.test(text)) return text; // product codes only, not QR links
      } catch {
        // No barcode in this photo
      }
    }
  } catch {
    // Reader unavailable: the server still reads printed barcode digits
  }
  return "";
}

function LabelUpload({ onMessage, onResult, onAnalyzed }) {
  const t = useT();
  const language = useContext(LanguageContext);
  const [photos, setPhotos] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [result, setResult] = useState(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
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

    try {
      const barcode = await barcodeFromPhotos(photos);
      if (barcode) formData.append("barcode", barcode);
      const response = await api.post("/verify", formData);
      setResult(response.data);
      onAnalyzed?.(response.data);
      onMessage(t("Food label analysis completed."));
    } catch (error) {
      onMessage(await errorMessage(error, "Unable to analyze the food label. Please try again."));
    } finally {
      setIsAnalyzing(false);
    }
  };

  // The barcode is read from the same label photos during analysis and shown
  // just above the verification results. No separate barcode input is asked.
  const resultBarcode = result?.barcode || result?.extracted?.barcode || "";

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
