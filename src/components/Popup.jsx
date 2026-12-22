import { useEffect, useState } from 'react';

const STYLE_CLASS = {
  primary: 'btn-primary',
  outline: 'btn-outline',
  danger: 'btn-danger',
};

export function Popup({ popup, onSubmit, onClose, pending = false, error = '' }) {
  const [text, setText] = useState('');
  const input = popup.input;
  const actions = popup.actions || [];
  const questions = popup.questions || [];
  const documents = popup.documents || [];
  const chips = popup.chips || [];
  const needsText = Boolean(input?.required);
  const disabled = pending || (needsText && !text.trim());

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        if (onClose) {
          e.preventDefault();
          onClose();
        }
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const tag = e.target?.tagName;
      if (tag === 'TEXTAREA' || tag === 'INPUT') return;
      const key = e.key.toLowerCase();
      const action = actions.find((a) => a.key && String(a.key).toLowerCase() === key);
      if (!action) return;
      e.preventDefault();
      if (!disabled) onSubmit({ action: action.id, text });
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [actions, disabled, onClose, onSubmit, text]);

  return (
    <div
      className="popup-overlay"
      onClick={(e) => {
        if (e.target === e.currentTarget && onClose) onClose();
      }}
    >
      <section
        className={`popup popup--${popup.type || 'approval'}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="popup-title"
      >
        <button
          type="button"
          className="popup-close"
          aria-label="Закрыть окно"
          title="Закрыть (Esc)"
          onClick={onClose}
        >
          ✕
        </button>
        <div className="popup-head">
          <span className="popup-kicker">{popup.kicker}</span>
          <span className="popup-wait">ОЖИДАНИЕ ОТВЕТА</span>
        </div>
        <h2 className="popup-title" id="popup-title">
          {popup.title}
        </h2>
        {popup.description ? <p className="popup-desc">{popup.description}</p> : null}
        {chips.length ? (
          <div className="popup-chips">
            {chips.map((chip, i) => (
              <span className="chip" key={`${chip}-${i}`}>
                {chip}
              </span>
            ))}
          </div>
        ) : null}

        {questions.length ? (
          <ol className="popup-questions">
            {questions.map((q, i) => (
              <li key={`${q.title}-${i}`}>
                <strong>{q.title}</strong>
                {q.body ? <p>{q.body}</p> : null}
                {q.recommended ? <p className="popup-recommended">Рекомендация: {q.recommended}</p> : null}
              </li>
            ))}
          </ol>
        ) : null}

        {documents.length ? (
          <div className="popup-docs">
            {documents.map((doc, i) => (
              <details className="popup-doc" key={`${doc.path || doc.label}-${i}`} open>
                <summary>
                  <span className="popup-doc-label">{doc.label}</span>
                  {doc.path ? <span className="popup-doc-path">{doc.path}</span> : null}
                </summary>
                <pre>{doc.text}</pre>
              </details>
            ))}
          </div>
        ) : null}

        {input ? (
          <label className="popup-field">
            <span>{input.label || 'ОТВЕТ'}</span>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={input.placeholder || ''}
              rows={input.required ? 5 : 3}
              autoFocus={popup.type === 'intent'}
              aria-label={input.label || 'Ответ'}
            />
          </label>
        ) : null}

        {error ? <p className="popup-error" role="alert">{error}</p> : null}

        <div className="popup-actions">
          {actions.map((a) => (
            <button
              key={a.id}
              type="button"
              className={`btn ${STYLE_CLASS[a.style] || 'btn-outline'}`}
              disabled={disabled}
              onClick={() => onSubmit({ action: a.id, text })}
            >
              {a.key ? <kbd>{a.key}</kbd> : null}
              {a.label}
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
