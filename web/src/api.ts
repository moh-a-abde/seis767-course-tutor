export type Source = {
  n: number
  doc: string
  locator: string
  module: string
  url: string
  pages: string
  kind: string
  preview: string
}

export type Live = { ran: boolean; tool: string; ok: boolean }

export type Status = 'searching' | 'checking_canvas' | 'writing'

export type Health = { course: string; chunks: number; model: string; embedder: string }

export type Quiz = { quiz_id: string; question: string; source: Source }

export type Grade = { verdict: 'correct' | 'incorrect' | ''; topic: string; note: string; raw: string }

export type ChatHandlers = {
  onStatus: (status: Status) => void
  onSources: (sources: Source[]) => void
  onLive: (live: Live) => void
  onToken: (text: string) => void
  onError: (message: string) => void
  onDone: () => void
}

async function failure(response: Response): Promise<Error> {
  try {
    const body = await response.json()
    return new Error(body.detail ?? response.statusText)
  } catch {
    return new Error(`The server answered ${response.status}.`)
  }
}

export async function getHealth(): Promise<Health> {
  const response = await fetch('/api/health')
  if (!response.ok) throw await failure(response)
  return response.json()
}

export async function newQuiz(): Promise<Quiz> {
  const response = await fetch('/api/quiz', { method: 'POST' })
  if (!response.ok) throw await failure(response)
  return response.json()
}

export async function gradeQuiz(quizId: string, answer: string): Promise<Grade> {
  const response = await fetch('/api/quiz/grade', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ quiz_id: quizId, answer }),
  })
  if (!response.ok) throw await failure(response)
  return response.json()
}

export async function streamChat(
  message: string,
  history: { role: string; content: string }[],
  handlers: ChatHandlers,
): Promise<void> {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, history }),
  })
  if (!response.ok || !response.body) {
    handlers.onError((await failure(response)).message)
    return
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let finished = false

  const dispatch = (block: string) => {
    let name = ''
    let data = ''
    for (const line of block.split('\n')) {
      if (line.startsWith('event: ')) name = line.slice(7)
      else if (line.startsWith('data: ')) data += line.slice(6)
    }
    if (!name) return
    const value = data ? JSON.parse(data) : null
    if (name === 'status') handlers.onStatus(value)
    else if (name === 'sources') handlers.onSources(value)
    else if (name === 'live') handlers.onLive(value)
    else if (name === 'token') handlers.onToken(value)
    else if (name === 'error') {
      finished = true
      handlers.onError(value)
    } else if (name === 'done') {
      finished = true
      handlers.onDone()
    }
  }

  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let cut = buffer.indexOf('\n\n')
    while (cut !== -1) {
      dispatch(buffer.slice(0, cut))
      buffer = buffer.slice(cut + 2)
      cut = buffer.indexOf('\n\n')
    }
  }
  if (buffer.trim()) dispatch(buffer)
  if (!finished) handlers.onError('The connection closed before the answer finished.')
}
