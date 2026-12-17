import { useEffect, useMemo, useRef, useState } from 'react'
import { getHealth, streamChat, type Health, type Live, type Source, type Status } from './api'
import { Answer, citedNumbers } from './components/Answer'
import { QuizView } from './components/QuizView'
import { SourcesPanel } from './components/SourcesPanel'

type Message = {
  id: number
  role: 'user' | 'assistant'
  content: string
  sources?: Source[]
  live?: Live | null
  status?: Status
  error?: string
  done?: boolean
}

const SUGGESTIONS = [
  {
    label: 'Lecture idea',
    text: 'What is retrieval augmented generation, and why can it still hallucinate?',
  },
  {
    label: 'Deadline · checks Canvas live',
    text: 'When is Final Project Part 2, the rough draft, due?',
  },
  {
    label: 'Sounds like the course',
    text: 'What is GraphRAG, and how does the lecture say it differs from retrieving vectors?',
  },
  {
    label: 'Added by hand',
    text: 'Where is the spare headset for the tutor demo, and what is the passphrase on the yellow card?',
  },
]

let nextId = 1

export default function App() {
  const [tab, setTab] = useState<'ask' | 'quiz'>('ask')
  const [health, setHealth] = useState<Health | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [selected, setSelected] = useState<number | null>(null)
  const [flash, setFlash] = useState<number | null>(null)
  const threadRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth(null))
  }, [])

  useEffect(() => {
    const thread = threadRef.current
    if (thread) thread.scrollTop = thread.scrollHeight
  }, [messages])

  useEffect(() => {
    const box = inputRef.current
    if (!box) return
    box.style.height = 'auto'
    box.style.height = `${Math.min(box.scrollHeight, 180)}px`
  }, [draft])

  const shown = useMemo(() => {
    const assistants = messages.filter((m) => m.role === 'assistant')
    return assistants.find((m) => m.id === selected) ?? assistants[assistants.length - 1] ?? null
  }, [messages, selected])

  const cited = useMemo(() => citedNumbers(shown?.content ?? ''), [shown])

  const patch = (id: number, change: Partial<Message> | ((m: Message) => Partial<Message>)) =>
    setMessages((all) =>
      all.map((m) => (m.id === id ? { ...m, ...(typeof change === 'function' ? change(m) : change) } : m)),
    )

  const send = async (text: string) => {
    const question = text.trim()
    if (!question || busy) return
    const history = messages
      .filter((m) => m.role === 'user' || (m.done && !m.error))
      .map((m) => ({ role: m.role, content: m.content }))
    const user: Message = { id: nextId++, role: 'user', content: question }
    const reply: Message = { id: nextId++, role: 'assistant', content: '', status: 'searching', live: null }
    setMessages((all) => [...all, user, reply])
    setSelected(null)
    setDraft('')
    setBusy(true)
    try {
      await streamChat(question, history, {
        onStatus: (status) => patch(reply.id, { status }),
        onSources: (sources) => patch(reply.id, { sources }),
        onLive: (live) => patch(reply.id, { live }),
        onToken: (token) => patch(reply.id, (m) => ({ content: m.content + token })),
        onError: (error) => patch(reply.id, { error, done: true }),
        onDone: () => patch(reply.id, { done: true }),
      })
    } catch (err) {
      patch(reply.id, { error: `Could not reach the tutor: ${(err as Error).message}`, done: true })
    } finally {
      setBusy(false)
      inputRef.current?.focus()
    }
  }

  const showCitation = (messageId: number, n: number) => {
    setSelected(messageId)
    setFlash(n)
    requestAnimationFrame(() =>
      document.getElementById(`source-${n}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }),
    )
    window.setTimeout(() => setFlash(null), 1600)
  }

  const reset = () => {
    setMessages([])
    setSelected(null)
    setDraft('')
    inputRef.current?.focus()
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="logo" aria-hidden>
            <span />
            <span />
            <span />
          </div>
          <div>
            <div className="brand-name">Course tutor</div>
            <div className="brand-sub">{health?.course ?? 'SEIS 767 · Conversational AI'}</div>
          </div>
        </div>

        <nav className="tabs" aria-label="Mode">
          <button className={tab === 'ask' ? 'active' : ''} onClick={() => setTab('ask')}>
            Ask
          </button>
          <button className={tab === 'quiz' ? 'active' : ''} onClick={() => setTab('quiz')}>
            Quiz
          </button>
        </nav>

        <div className="stats">
          {health ? (
            <>
              <span>
                <b>{health.chunks.toLocaleString()}</b> passages
              </span>
              <span className="sep" />
              <span>{health.model}</span>
            </>
          ) : (
            <span>Connecting…</span>
          )}
        </div>
      </header>

      {tab === 'quiz' ? (
        <QuizView />
      ) : (
        <div className="workspace">
          <section className="column">
            <div className="thread" ref={threadRef}>
              {messages.length === 0 ? (
                <div className="intro">
                  <span className="kicker">Ask about the course</span>
                  <h1>Answers from the Canvas course, with the page they came from</h1>
                  <p>
                    Every claim cites a passage as [S1]. If the passage is not in the course files, the tutor
                    says “Not in the course notes.”
                  </p>
                  <div className="suggestions">
                    {SUGGESTIONS.map((s) => (
                      <button key={s.text} className="suggestion" onClick={() => send(s.text)}>
                        <span className="suggestion-label">{s.label}</span>
                        <span className="suggestion-text">{s.text}</span>
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="messages">
                  {messages.map((m) =>
                    m.role === 'user' ? (
                      <div key={m.id} className="bubble-row">
                        <div className="bubble">{m.content}</div>
                      </div>
                    ) : (
                      <div
                        key={m.id}
                        className={`reply${shown?.id === m.id && messages.length > 2 ? ' selected' : ''}`}
                        onClick={() => setSelected(m.id)}
                      >
                        <div className="reply-head">
                          <span className="avatar" aria-hidden>
                            T
                          </span>
                          Tutor
                          {m.live?.ran && <span className="pill good">Live check</span>}
                        </div>
                        <Answer
                          content={m.content}
                          status={m.status}
                          streaming={!m.done}
                          error={m.error}
                          onCite={(n) => showCitation(m.id, n)}
                        />
                      </div>
                    ),
                  )}
                </div>
              )}
            </div>

            <form
              className="composer"
              onSubmit={(event) => {
                event.preventDefault()
                send(draft)
              }}
            >
              <div className="composer-box">
                <textarea
                  ref={inputRef}
                  value={draft}
                  rows={1}
                  autoFocus
                  placeholder="Ask about a lecture, a reading, or a due date"
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && !event.shiftKey) {
                      event.preventDefault()
                      send(draft)
                    }
                  }}
                />
                <button className="send" type="submit" disabled={busy || !draft.trim()} aria-label="Send">
                  <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden>
                    <path d="M5 12h13M13 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </button>
              </div>
              <div className="composer-foot">
                <span>Enter to send · Shift+Enter for a new line</span>
                {messages.length > 0 && (
                  <button type="button" className="text-button" onClick={reset} disabled={busy}>
                    New chat
                  </button>
                )}
              </div>
            </form>
          </section>

          <SourcesPanel
            sources={shown?.sources ?? []}
            live={shown?.live ?? null}
            cited={cited}
            settled={Boolean(shown?.done)}
            flash={flash}
          />
        </div>
      )}
    </div>
  )
}
