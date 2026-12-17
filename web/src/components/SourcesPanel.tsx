import type { Live, Source } from '../api'
import { SourceCard } from './SourceCard'

type Props = {
  sources: Source[]
  live: Live | null
  cited: Set<number>
  settled: boolean
  flash: number | null
}

export function SourcesPanel({ sources, live, cited, settled, flash }: Props) {
  const anyCited = cited.size > 0
  return (
    <aside className="panel">
      <div className="panel-head">
        <span className="kicker">Sources</span>
        {sources.length > 0 && (
          <span className="panel-count">
            {anyCited ? `${cited.size} of ${sources.length} cited` : `${sources.length} retrieved`}
          </span>
        )}
      </div>

      {live?.ran && (
        <div className={`live-card${live.ok ? '' : ' failed'}`}>
          <div className="live-title">
            <span className="live-dot" />
            {live.ok ? 'Checked Canvas live' : 'Live check failed'}
          </div>
          <p>
            <code>{live.tool}</code> ran through the Canvas MCP server at question time, because a due
            date can change after the crawl.
          </p>
        </div>
      )}

      {sources.length === 0 ? (
        <div className="panel-empty">
          <div className="empty-stack">
            <span />
            <span />
            <span />
          </div>
          <p>The five passages the answer may cite appear here, with the page they came from.</p>
        </div>
      ) : (
        <div className="source-list">
          {sources.map((source) => (
            <SourceCard
              key={`${source.n}-${source.doc}-${source.locator}`}
              source={source}
              cited={cited.has(source.n)}
              dimmed={settled && anyCited && !cited.has(source.n)}
              flash={flash === source.n}
            />
          ))}
        </div>
      )}
    </aside>
  )
}
