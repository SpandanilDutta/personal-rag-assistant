import axiosInstance from "./Instance/axiosInstance.js";

export const askApi = {
  ask: (chatId, question, pastedCode) =>
    axiosInstance.post(`/chats/${chatId}/ask`, {
      question,
      pasted_code: pastedCode?.trim() ? pastedCode : null,
    }),
};
