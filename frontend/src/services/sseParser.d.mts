export type SseEvent = { event: string; data: any }
export function createSseParser(): { push(chunk: string): SseEvent[] }
