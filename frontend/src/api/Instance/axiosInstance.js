import axios from "axios";
import { API_BASE_URL } from "../../config/env.js";

const axiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000,
});

axiosInstance.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const detail =
      error?.response?.data?.detail ||
      error?.message ||
      "Unexpected network error";
    return Promise.reject(new Error(detail));
  }
);

export default axiosInstance;
