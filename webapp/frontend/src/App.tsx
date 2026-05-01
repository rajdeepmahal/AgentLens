import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { ConfigPanelProvider } from './contexts/ConfigPanelContext'
import { ChatProvider } from './contexts/ChatContext'
import Layout from './components/Layout'
import ChatPage from './pages/ChatPage'
import RunDetail from './pages/RunDetail'
import HowItWorksPage from './pages/HowItWorksPage'
import HelpPage from './pages/HelpPage'
import RunHistory from './pages/RunHistory'
import IRChatTestingPage from './pages/IRChatTestingPage'
import { FEATURE_FLAGS } from './featureFlags'

function App() {
  return (
    <BrowserRouter>
      <ConfigPanelProvider>
        <ChatProvider>
          <Routes>
            <Route path="/" element={<Layout />}>
              <Route index element={<ChatPage />} />
              <Route path="chat" element={<Navigate to="/" replace />} />
              <Route path="new-run" element={<Navigate to="/" replace />} />
              <Route path="runs" element={<RunHistory />} />
              <Route path="runs/:runId" element={<RunDetail />} />
              {FEATURE_FLAGS.HOW_IT_WORKS_ENABLED && (
                <Route path="how-it-works" element={<HowItWorksPage />} />
              )}
              {FEATURE_FLAGS.IR_CHAT_ENABLED && (
                <Route path="ir-chat" element={<IRChatTestingPage />} />
              )}
              <Route path="help" element={<HelpPage />} />
            </Route>
          </Routes>
        </ChatProvider>
      </ConfigPanelProvider>
    </BrowserRouter>
  )
}

export default App
