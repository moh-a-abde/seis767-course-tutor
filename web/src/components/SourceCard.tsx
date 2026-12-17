import type { Source } from '../api'

const KIND_LABELS: Record<string, string> = {
  pdf: 'PDF',
  assignment: 'Assignment',
  announcement: 'Announcement',
  page: 'Page',
  discussion: 'Discussion',
  quiz: 'Quiz',
  link: 'Link',
  syllabus: 'Syllabus',
  module: 'Module',
  text: 'Canvas text',
}

const BY_HAND = 'Added by hand'

function place(source: Source): string {
  if (source.kind === 'pdf' && source.pages) {
    return source.pages.includes('–') ? `pages ${source.pages}` : `page ${source.pages}`
  }
  return source.locator.startsWith('section') ? '' : source.locator
}

type Props = {
  source: Source
  cited?: boolean
  dimmed?: boolean
  flash?: boolean
  label?: string
}

export function SourceCard({ source, cited, dimmed, flash, label }: Props) {
  const kind = source.module === BY_HAND ? 'Not on Canvas' : (KIND_LABELS[source.kind] ?? source.kind)
  const where = place(source)
  const classes = ['source', cited && 'cited', dimmed && 'dimmed', flash && 'flash']
    .filter(Boolean)
    .join(' ')
  return (
    <article id={`source-${source.n}`} className={classes}>
      <header className="source-head">
        <span className="tag">{label ?? `S${source.n}`}</span>
        <div className="source-title">
          <strong>{source.doc}</strong>
          {where && <span>{where}</span>}
        </div>
        {cited && <span className="cited-mark">Cited</span>}
      </header>
      <div className="source-meta">
        {source.module && <span className="pill">{source.module}</span>}
        {kind && <span className="pill quiet">{kind}</span>}
      </div>
      <p className="source-preview">{source.preview}</p>
      {source.url && (
        <a className="source-link" href={source.url} target="_blank" rel="noreferrer">
          Open in Canvas <span aria-hidden>↗</span>
        </a>
      )}
    </article>
  )
}
