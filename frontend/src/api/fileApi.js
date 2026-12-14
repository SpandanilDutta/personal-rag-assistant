import axiosInstance from "./Instance/axiosInstance.js";

export const fileApi = {
  uploadFiles: (chatId, fileList) => {
    const form = new FormData();
    for (const file of fileList) {
      form.append("files", file);
    }
    return axiosInstance.post(`/chats/${chatId}/upload`, form);
  },
  ingestText: (chatId, filename, content) =>
    axiosInstance.post(`/chats/${chatId}/ingest/text`, { filename, content }),
  deleteFile: (chatId, fileId) =>
    axiosInstance.delete(`/chats/${chatId}/files/${fileId}`),
  getFileUrl: (chatId, fileId) =>
    axiosInstance.get(`/chats/${chatId}/files/${fileId}/url`),
};
