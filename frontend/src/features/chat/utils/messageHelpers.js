export function isUserMessage(message) {
  return message?.role === "user";
}
