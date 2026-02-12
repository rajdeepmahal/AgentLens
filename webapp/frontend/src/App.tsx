import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/Layout'
import NewRun from './pages/NewRun'
import RunDetail from './pages/RunDetail'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Navigate to="/new-run" replace />} />
          <Route path="new-run" element={<NewRun />} />
          <Route path="runs/:runId" element={<RunDetail />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App
