import axiosInstance from "./Instance/axiosInstance.js";

export const usageApi = {
  getUsage: () => axiosInstance.get("/usage"),
};
