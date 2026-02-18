import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { ConfigPanelProvider } from './contexts/ConfigPanelContext'
import { ChatProvider } from './contexts/ChatContext'
import Layout from './components/Layout'
import ChatPage from './pages/ChatPage'
import RunDetail from './pages/RunDetail'

function App() {
  return (
    <BrowserRouter>
      <ConfigPanelProvider>
        <ChatProvider>
          <Routes>
            <Route path="/" element={<Layout />}>
              <Route index element={<Navigate to="/chat" replace />} />
              <Route path="chat" element={<ChatPage />} />
              <Route path="new-run" element={<Navigate to="/chat" replace />} />
              <Route path="runs/:runId" element={<RunDetail />} />
            </Route>
          </Routes>
        </ChatProvider>
      </ConfigPanelProvider>
    </BrowserRouter>
  )
}

export default App
