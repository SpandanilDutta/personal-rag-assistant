export function validatePastePayload(filename, content) {
  if (!filename.trim()) return "Filename is required.";
  if (!content.trim()) return "Content cannot be empty.";
  return null;
}
