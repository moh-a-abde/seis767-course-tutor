import { useEffect, useState } from 'react'
import { gradeQuiz, newQuiz, type Grade, type Quiz } from '../api'
import { SourceCard } from './SourceCard'

const MISSED_KEY = 'tutor.missed'

function loadMissed(): string[] {
  try {
    return JSON.parse(localStorage.getItem(MISSED_KEY) ?? '[]')
  } catch {
    return []
  }
}

export function QuizView() {
  const [quiz, setQuiz] = useState<Quiz | null>(null)
  const [answer, setAnswer] = useState('')
  const [grade, setGrade] = useState<Grade | null>(null)
  const [busy, setBusy] = useState<'asking' | 'grading' | null>(null)
  const [error, setError] = useState('')
  const [missed, setMissed] = useState<string[]>(loadMissed)

  useEffect(() => {
    localStorage.setItem(MISSED_KEY, JSON.stringify(missed))
  }, [missed])

  const ask = async () => {
    setBusy('asking')
    setError('')
    setGrade(null)
    setAnswer('')
    try {
      setQuiz(await newQuiz())
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(null)
    }
  }

  const check = async () => {
    if (!quiz || !answer.trim()) return
    setBusy('grading')
    setError('')
    try {
      const result = await gradeQuiz(quiz.quiz_id, answer)
      setGrade(result)
      if (result.verdict === 'incorrect' && result.topic) {
        setMissed((topics) => (topics.includes(result.topic) ? topics : [...topics, result.topic]))
      }
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="workspace">
      <section className="column quiz-column">
        <div className="quiz-inner">
          <div className="intro compact">
            <span className="kicker">Quiz</span>
            <h1>One question from a handout page</h1>
            <p>Claude writes a question from one page, then grades your answer against that page only.</p>
          </div>

          {!quiz && (
            <button className="primary big" onClick={ask} disabled={busy !== null}>
              {busy === 'asking' ? 'Writing a question…' : 'Give me a question'}
            </button>
          )}

          {quiz && (
            <div className="quiz-card">
              <span className="kicker">Question</span>
              <p className="quiz-question">{quiz.question}</p>
              <textarea
                value={answer}
                onChange={(event) => setAnswer(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) check()
                }}
                placeholder="Answer in your own words."
                rows={4}
                disabled={grade !== null || busy !== null}
              />
              <div className="quiz-actions">
                {grade === null ? (
                  <button className="primary" onClick={check} disabled={!answer.trim() || busy !== null}>
                    {busy === 'grading' ? 'Checking…' : 'Check my answer'}
                  </button>
                ) : (
                  <button className="primary" onClick={ask} disabled={busy !== null}>
                    {busy === 'asking' ? 'Writing a question…' : 'Next question'}
                  </button>
                )}
                <span className="hint">⌘ Enter to check</span>
              </div>
            </div>
          )}

          {grade && (
            <div className={`verdict ${grade.verdict || 'unknown'}`}>
              <div className="verdict-title">
                {grade.verdict === 'correct'
                  ? 'Correct'
                  : grade.verdict === 'incorrect'
                    ? 'Not quite'
                    : 'Graded'}
                {grade.verdict === 'incorrect' && grade.topic && <span className="pill">{grade.topic}</span>}
              </div>
              <p>{grade.note || grade.raw}</p>
            </div>
          )}

          {error && <div className="error-banner">{error}</div>}
        </div>
      </section>

      <aside className="panel">
        <div className="panel-head">
          <span className="kicker">Source page</span>
        </div>
        {quiz && grade ? (
          <SourceCard source={quiz.source} label="Page" />
        ) : (
          <div className="panel-empty small">
            <p>{quiz ? 'The page appears after you answer, so it does not give the answer away.' : 'No question yet.'}</p>
          </div>
        )}

        <div className="panel-head spaced">
          <span className="kicker">Missed topics</span>
          {missed.length > 0 && (
            <button className="text-button" onClick={() => setMissed([])}>
              Clear
            </button>
          )}
        </div>
        {missed.length === 0 ? (
          <div className="panel-empty small">
            <p>None yet. A wrong answer adds its topic here.</p>
          </div>
        ) : (
          <ul className="missed-list">
            {missed.map((topic) => (
              <li key={topic}>{topic}</li>
            ))}
          </ul>
        )}
      </aside>
    </div>
  )
}
