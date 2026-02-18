import { useEffect, useRef } from 'react';
import { Zap } from 'lucide-react';
import ChatBubble from './ChatBubble';
import type { ChatMessage, RunCompletedEvent } from '../types';

interface ChatFeedProps {
  messages: ChatMessage[];
  onToggleScenario: (messageId: string, scenarioId: number) => void;
  onToggleAll: (messageId: string) => void;
  onRun: (messageId: string) => void;
  onRunComplete: (results: RunCompletedEvent) => void;
  isRunActive: boolean;
}

function WelcomeState() {
  return (
    <div className="flex-1 flex items-center justify-center">
      <div className="text-center animate-fade-in">
        <div className="w-16 h-16 bg-gradient-to-br from-violet-400 to-indigo-500 rounded-2xl flex items-center justify-center mx-auto mb-5 shadow-lg shadow-violet-500/25">
          <Zap className="w-8 h-8 text-white" />
        </div>
        <h2 className="text-xl font-bold bg-gradient-to-r from-primary-700 via-primary-600 to-indigo-600 bg-clip-text text-transparent">
          Q-Agent Eval
        </h2>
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
    <div className="flex-1 overflow-y-auto scrollbar-thin px-4 py-6">
      <div className="max-w-3xl mx-auto space-y-4">
        {messages.map((msg) => (
          <ChatBubble
            key={msg.id}
            message={msg}
            onToggleScenario={onToggleScenario}
            onToggleAll={onToggleAll}
            onRun={onRun}
            onRunComplete={onRunComplete}
            isRunActive={isRunActive}
          />
        ))}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
