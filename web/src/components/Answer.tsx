import ReactMarkdown from 'react-markdown'
import type { Status } from '../api'

const STATUS_TEXT: Record<Status, string> = {
  searching: 'Searching the course…',
  checking_canvas: 'Checking Canvas live…',
  writing: 'Writing…',
}

const REFUSAL = 'Not in the course notes'

const CITATION = /\[(S\d+(?:\s*[,;]\s*S\d+)*)\]/g

export function citedNumbers(text: string): Set<number> {
  const found = new Set<number>()
  for (const group of text.matchAll(CITATION)) {
    for (const label of group[1].matchAll(/S(\d+)/g)) found.add(Number(label[1]))
  }
  return found
}

function linkCitations(text: string): string {
  return text.replace(CITATION, (_whole, inner: string) =>
    inner
      .split(/\s*[,;]\s*/)
      .map((label) => `[${label}](#cite-${label.slice(1)})`)
      .join(' '),
  )
}

type Props = {
  content: string
  status?: Status
  streaming: boolean
  error?: string
  onCite: (n: number) => void
}

export function Answer({ content, status, streaming, error, onCite }: Props) {
  const refused = content.trimStart().startsWith(REFUSAL)
  const waiting = streaming && !content

  return (
    <div className={`answer${streaming ? ' streaming' : ''}${refused ? ' refused' : ''}`}>
      {refused && (
        <div className="refusal-flag">
          <span className="dot" /> Refused: the answer is not in the retrieved passages
        </div>
      )}
      {waiting && status && (
        <div className="status-line">
          <span className="pulse" />
          {STATUS_TEXT[status]}
        </div>
      )}
      {content && (
        <div className="md">
          <ReactMarkdown
            components={{
              a: ({ href, children }) => {
                if (href?.startsWith('#cite-')) {
                  const n = Number(href.slice(6))
                  return (
                    <button type="button" className="cite" onClick={() => onCite(n)}>
                      {children}
                    </button>
                  )
                }
                return (
                  <a href={href} target="_blank" rel="noreferrer">
                    {children}
                  </a>
                )
              },
            }}
          >
            {linkCitations(content)}
          </ReactMarkdown>
        </div>
      )}
      {error && <div className="error-banner">{error}</div>}
    </div>
  )
}
