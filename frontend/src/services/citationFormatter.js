export function formatCitationTitle(cit) {
  return cit?.chunk_id ? `[${cit.chunk_id}]` : "[citation]";
}
