import axios from "axios";

// The dev server talks to the local API. A built website uses the address it was served from.
const baseURL =
  import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

export const api = axios.create({ baseURL });

export async function errorMessage(error, fallback) {
  if (!error.response) {
    return "Unable to connect to the backend. Please check that the Python server is running.";
  }
  let data = error.response.data;
  // PDF requests receive errors as a Blob.
  if (data instanceof Blob) {
    data = await data.text().then(JSON.parse).catch(() => null);
  }
  return typeof data?.detail === "string" ? data.detail : fallback;
}
