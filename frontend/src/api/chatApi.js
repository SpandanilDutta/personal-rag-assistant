import axiosInstance from "./Instance/axiosInstance.js";

export const chatApi = {
  listChats: () => axiosInstance.get("/chats"),
  createChat: (title) => axiosInstance.post("/chats", { title }),
  getChat: (chatId) => axiosInstance.get(`/chats/${chatId}`),
  deleteChat: (chatId) => axiosInstance.delete(`/chats/${chatId}`),
};
