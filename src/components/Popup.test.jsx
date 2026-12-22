import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { Popup } from './Popup.jsx';

const intentPopup = {
  type: 'intent',
  kicker: '01 · БРИФ',
  title: 'Опишите intent изменения',
  description: 'Свободный ввод',
  input: { label: 'INTENT', placeholder: 'Опишите', required: true },
  actions: [{ id: 'submit', label: 'ПЕРЕДАТЬ INTENT', style: 'primary', key: 'Enter' }],
};

describe('Popup', () => {
  it('renders intent popup and submits free text', () => {
    const onSubmit = vi.fn();
    const onClose = vi.fn();
    render(<Popup popup={intentPopup} onSubmit={onSubmit} onClose={onClose} />);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    const button = screen.getByRole('button', { name: /ПЕРЕДАТЬ INTENT/ });
    expect(button).toBeDisabled();
    fireEvent.change(screen.getByLabelText('INTENT'), { target: { value: 'Добавить health-check' } });
    expect(button).not.toBeDisabled();
    fireEvent.click(button);
    expect(onSubmit).toHaveBeenCalledWith({ action: 'submit', text: 'Добавить health-check' });

    fireEvent.click(screen.getByRole('button', { name: 'Закрыть окно' }));
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(2);
    fireEvent.click(document.querySelector('.popup-overlay'));
    expect(onClose).toHaveBeenCalledTimes(3);
  });

  it('renders grill questions and answer actions', () => {
    const onSubmit = vi.fn();
    const popup = {
      type: 'grill',
      kicker: 'H1 · ДОПРОС',
      title: 'Ответьте на вопросы агента',
      description: 'Ответы свободным текстом',
      questions: [
        { title: 'Объём', body: 'Что изменить?', recommended: 'Минимальный файл' },
        { title: 'Проверка', body: 'Как проверить?', recommended: 'Тест' },
      ],
      input: { label: 'ВАШИ ОТВЕТЫ', required: false },
      actions: [
        { id: 'more', label: 'ОТВЕТИТЬ И ПРОДОЛЖИТЬ', style: 'outline', key: 'R' },
        { id: 'done', label: 'ДОСТАТОЧНО, К PRD', style: 'primary', key: 'A' },
      ],
    };
    render(<Popup popup={popup} onSubmit={onSubmit} />);
    expect(screen.getByText('Объём')).toBeInTheDocument();
    expect(screen.getByText('Рекомендация: Тест')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('ВАШИ ОТВЕТЫ'), { target: { value: 'Ответы' } });
    fireEvent.click(screen.getByRole('button', { name: /ДОСТАТОЧНО, К PRD/ }));
    expect(onSubmit).toHaveBeenCalledWith({ action: 'done', text: 'Ответы' });
  });

  it('renders approval documents, comment and keyboard shortcut', () => {
    const onSubmit = vi.fn();
    const popup = {
      type: 'approval',
      kicker: 'H2 · PRD',
      title: 'Подтверждение PRD',
      description: 'Проверьте PRD',
      chips: ['intent учтён'],
      documents: [{ label: 'PRD', path: 'docs/prd/demo.md', text: '# PRD\n\n## Цель\nПриветствие' }],
      input: { label: 'КОММЕНТАРИЙ (ДЛЯ ДОРАБОТКИ)', required: false },
      actions: [
        { id: 'approve', label: 'СОГЛАСОВАТЬ PRD', style: 'primary', key: 'A' },
        { id: 'rework', label: 'НА ДОРАБОТКУ', style: 'outline', key: 'R' },
        { id: 'reject', label: 'ОТКЛОНИТЬ', style: 'danger', key: 'X' },
      ],
    };
    render(<Popup popup={popup} onSubmit={onSubmit} />);
    expect(screen.getByText('docs/prd/demo.md')).toBeInTheDocument();
    expect(screen.getByText(/Приветствие/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('КОММЕНТАРИЙ (ДЛЯ ДОРАБОТКИ)'), { target: { value: 'Уточнить' } });
    fireEvent.click(screen.getByRole('button', { name: /СОГЛАСОВАТЬ PRD/ }));
    expect(onSubmit).toHaveBeenLastCalledWith({ action: 'approve', text: 'Уточнить' });
    fireEvent.keyDown(document, { key: 'r' });
    expect(onSubmit).toHaveBeenLastCalledWith({ action: 'rework', text: 'Уточнить' });
  });

  it('renders final sync+archive confirmation with summary', () => {
    const onSubmit = vi.fn();
    const popup = {
      type: 'release',
      kicker: 'H4 · СБОРКА ЗАВЕРШЕНА',
      title: 'Подтверждаете sync и archive?',
      description: 'Подтверждаете ли вы sync и archive реализованного OpenSpec change?',
      documents: [{ label: 'SUMMARY', path: 'summaries/demo.md', text: '# Summary\n- Готово' }],
      input: { label: 'КОММЕНТАРИЙ', required: false },
      actions: [{ id: 'approve', label: 'ДА, SYNC + ARCHIVE', style: 'primary', key: 'A' }],
    };
    render(<Popup popup={popup} onSubmit={onSubmit} />);
    expect(screen.getByText('Подтверждаете sync и archive?')).toBeInTheDocument();
    expect(screen.getByText('summaries/demo.md')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /ДА, SYNC \+ ARCHIVE/ }));
    expect(onSubmit).toHaveBeenCalledWith({ action: 'approve', text: '' });
  });
});
