/**
 * Incremental parser for server-sent events delivered in arbitrary text chunks.
 * Feed it chunks with `push`; it returns the complete events seen so far.
 */
export function createSseParser() {
  let buffer = ''
  return {
    push(chunk) {
      buffer += chunk.replace(/\r\n/g, '\n')
      const events = []
      let boundary
      while ((boundary = buffer.indexOf('\n\n')) !== -1) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        let event = 'message'
        const data = []
        for (const line of block.split('\n')) {
          if (line.startsWith('event:')) event = line.slice(6).trim()
          else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
        }
        if (!data.length) continue
        try {
          events.push({ event, data: JSON.parse(data.join('\n')) })
        } catch {
          // ignore malformed events rather than breaking the stream
        }
      }
      return events
    },
  }
}
