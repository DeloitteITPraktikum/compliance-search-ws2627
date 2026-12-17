const LOCAL_BACKEND_URL = "http://127.0.0.1:8000";
const DEPLOYED_BACKEND_URL = "https://compliance-search-ws2627.onrender.com";

export const BACKEND_URL =
  process.env.BACKEND_URL ||
  (process.env.NODE_ENV === "production" ? DEPLOYED_BACKEND_URL : LOCAL_BACKEND_URL);
