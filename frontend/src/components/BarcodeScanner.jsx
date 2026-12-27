import { useEffect, useRef, useState } from "react";
import { Camera, ImagePlus, X } from "lucide-react";

// Loaded on first use, so the barcode library does not slow down the first page load.
const createReader = async () => {
  const { BrowserMultiFormatReader } = await import("@zxing/browser");
  return new BrowserMultiFormatReader();
};

import { useT } from "../i18n";
function BarcodeScanner({ onDetected, onMessage }) {
  const t = useT();
  const videoRef = useRef(null);
  const [scanning, setScanning] = useState(false);
  const detectedRef = useRef(onDetected);
  const messageRef = useRef(onMessage);

  useEffect(() => {
    detectedRef.current = onDetected;
    messageRef.current = onMessage;
  });

  useEffect(() => {
    if (!scanning) return undefined;
    let controls;
    let stopped = false;

    createReader()
      .then((reader) => {
        if (stopped) return undefined;
        return reader.decodeFromConstraints(
          { video: { facingMode: "environment" } },
          videoRef.current,
          (result) => {
            if (result && !stopped) {
              stopped = true;
              setScanning(false);
              detectedRef.current(result.getText());
            }
          }
        );
      })
      .then((value) => {
        controls = value;
        if (stopped) controls?.stop();
      })
      .catch(() => {
        setScanning(false);
        messageRef.current("Camera not available. Allow camera access, or scan from a photo.");
      });

    return () => {
      stopped = true;
      controls?.stop();
    };
  }, [scanning]);

  const scanPhoto = async (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    const url = URL.createObjectURL(file);
    try {
      const reader = await createReader();
      const result = await reader.decodeFromImageUrl(url);
      detectedRef.current(result.getText());
    } catch {
      messageRef.current("No barcode found in that photo. Try a closer, sharper one.");
    } finally {
      URL.revokeObjectURL(url);
    }
  };

  return (
    <div className="scanner">
      <div className="button-row">
        <button type="button" className="secondary-button" onClick={() => setScanning(!scanning)}>
          {scanning ? <X size={16} /> : <Camera size={16} />}
          {t(scanning ? "Stop camera" : "Scan with camera")}
        </button>
        <label className="secondary-button">
          <ImagePlus size={16} />
          {t("Scan from photo")}
          <input type="file" accept="image/*" className="visually-hidden" onChange={scanPhoto} />
        </label>
      </div>
      {scanning && <video ref={videoRef} className="scanner-video" muted playsInline />}
    </div>
  );
}

export default BarcodeScanner;
