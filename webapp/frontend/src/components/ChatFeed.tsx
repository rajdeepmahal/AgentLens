import { useEffect, useRef } from 'react';
import ChatBubble from './ChatBubble';
import detectiveIcon from '../assets/detective.apng';
import type { ChatMessage, RunCompletedEvent } from '../types';

interface ChatFeedProps {
  messages: ChatMessage[];
  onToggleScenario: (messageId: string, scenarioId: number) => void;
  onToggleAll: (messageId: string) => void;
  onRun: (messageId: string) => void;
  onRunComplete: (results: RunCompletedEvent) => void;
  onRemoveMessage: (messageId: string) => void;
  isRunActive: boolean;
}

function WelcomeState() {
  return (
    <div className="flex-1 flex items-center justify-center">
      <div className="text-center">
        <div className="relative w-56 h-56 mx-auto mb-6">
          <div className="absolute inset-0 rounded-full bg-violet-500/20 blur-2xl animate-pulse-soft" />
          <img
            src={detectiveIcon}
            alt="AgentLens"
            className="relative w-56 h-56 animate-logo-entrance drop-shadow-[0_0_24px_rgba(139,92,246,0.5)]"
          />
        </div>
        <h2
          className="font-f1-wide text-4xl font-extrabold bg-gradient-to-r from-violet-600 via-primary-400 to-indigo-600 bg-clip-text text-transparent tracking-wider animate-fade-in-up-delay-1"
          style={{ transform: 'scaleY(1.25)', transformOrigin: 'center' }}
        >
          AgentLens
        </h2>
        <p className="mt-3 font-f1 text-sm text-surface-400 dark:text-surface-500 font-medium tracking-widest animate-fade-in-up-delay-2"
          style={{ transform: 'scaleY(1.15)', transformOrigin: 'center' }}
        >
          Evaluation Framework
        </p>
      </div>
    </div>
  );
}

export default function ChatFeed({
  messages,
  onToggleScenario,
  onToggleAll,
  onRun,
  onRunComplete,
  onRemoveMessage,
  isRunActive,
}: ChatFeedProps) {
  const bottomRef = useRef<HTMLDivElement>(null);
  const prevLengthRef = useRef(messages.length);

  // Auto-scroll only when messages.length changes (not on checkbox toggles)
  useEffect(() => {
    if (messages.length !== prevLengthRef.current) {
      prevLengthRef.current = messages.length;
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages.length]);

  if (messages.length === 0) {
    return <WelcomeState />;
  }

  return (
    <div className="flex-1 overflow-y-auto scrollbar-thin py-6">
      <div className="max-w-5xl mx-auto px-4 space-y-4">
        {messages.map((msg) => (
          <ChatBubble
            key={msg.id}
            message={msg}
            onToggleScenario={onToggleScenario}
            onToggleAll={onToggleAll}
            onRun={onRun}
            onRunComplete={onRunComplete}
            onRemoveMessage={onRemoveMessage}
            isRunActive={isRunActive}
          />
        ))}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
