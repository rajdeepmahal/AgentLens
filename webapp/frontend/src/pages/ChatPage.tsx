import ChatFeed from '../components/ChatFeed';
import ChatInput from '../components/ChatInput';
import ConfigSlideOver from '../components/ConfigSlideOver';
import { useChat } from '../contexts/ChatContext';

export default function ChatPage() {
  const {
    messages,
    isRunActive,
    handleSendFile,
    handleToggleScenario,
    handleToggleAll,
    handleRun,
    handleRunComplete,
    handleConfigChange,
    clearMessages,
  } = useChat();

  return (
    <div className="flex flex-col h-[calc(100vh-0px)] animate-fade-in">
      <ChatFeed
        messages={messages}
        onToggleScenario={handleToggleScenario}
        onToggleAll={handleToggleAll}
        onRun={handleRun}
        onRunComplete={handleRunComplete}
        isRunActive={isRunActive}
      />
      <ChatInput
        onSendFile={handleSendFile}
        onClear={clearMessages}
        disabled={isRunActive}
        hasMessages={messages.length > 0}
      />
      <ConfigSlideOver onConfigChange={handleConfigChange} />
    </div>
  );
}
