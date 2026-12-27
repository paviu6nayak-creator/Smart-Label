import { useEffect, useRef, useState } from "react";
import { Sparkles, Upload, X } from "lucide-react";
import { api, errorMessage } from "../api";
import VerificationResult from "./VerificationResult";

const MAX_PHOTOS = 8;

function LabelUpload({ barcode, onMessage }) {
  const [photos, setPhotos] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [result, setResult] = useState(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const photosRef = useRef(photos);

  useEffect(() => {
    photosRef.current = photos;
  }, [photos]);
  useEffect(() => () => photosRef.current.forEach((p) => URL.revokeObjectURL(p.url)), []);

  const addFiles = (list) => {
    const images = [...list].filter((file) => file.type.startsWith("image/"));
    if (images.length < list.length) onMessage("Only image files can be added.");
    else if (photos.length + images.length > MAX_PHOTOS) onMessage(`You can add up to ${MAX_PHOTOS} photos.`);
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
      onMessage("Please upload a food label image first.");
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
      onMessage("Food label analysis completed.");
    } catch (error) {
      onMessage(await errorMessage(error, "Unable to analyze the food label. Please try again."));
    } finally {
      setIsAnalyzing(false);
    }
  };

  const download = async () => {
    setIsDownloading(true);
    try {
      const response = await api.post("/report.pdf", result, { responseType: "blob" });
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
          <h3>{photos.length ? "Add More Photos" : "Upload Your Food Label"}</h3>
          <p>
            Drag your images here or <span>browse files</span>
          </p>
          <small>Up to {MAX_PHOTOS} photos of one product. Include every side of the pack.</small>
        </label>

        {photos.length > 0 && (
          <div className="photo-grid">
            {photos.map((photo, index) => (
              <figure key={photo.id} className="preview-area">
                <img src={photo.url} alt={`Label ${index + 1}`} />
                <figcaption className="preview-info">
                  {index + 1}. {photo.file.name}
                </figcaption>
                <button type="button" className="remove-button" onClick={() => removePhoto(photo)}>
                  <X size={16} />
                  Remove
                </button>
              </figure>
            ))}
          </div>
        )}

        <button type="button" className="primary-button upload-button" onClick={analyze} disabled={isAnalyzing}>
          {isAnalyzing ? "Analyzing..." : "Analyze Label"}
          <Sparkles size={17} />
        </button>
      </div>

      {result && <VerificationResult result={result} onDownload={download} isDownloading={isDownloading} />}
    </>
  );
}

export default LabelUpload;
