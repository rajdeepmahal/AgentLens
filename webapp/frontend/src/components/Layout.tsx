import { Outlet, NavLink } from 'react-router-dom';
import { Zap, MessageSquare, Settings2 } from 'lucide-react';
import { useConfigPanel } from '../contexts/ConfigPanelContext';
import { useChat } from '../contexts/ChatContext';

const navItems = [
  { label: 'Chat', icon: MessageSquare, to: '/chat' },
];

export default function Layout() {
  const { toggle } = useConfigPanel();
  const { isRunActive } = useChat();

  return (
    <div className="flex min-h-screen">
      {/* Fixed Sidebar */}
      <aside className="fixed inset-y-0 left-0 w-48 xl:w-60 bg-gradient-to-b from-[#1e1b4b] to-[#312e81] border-r border-indigo-900/50 flex flex-col z-40">
        {/* Logo */}
        <div className="flex items-center gap-3 px-5 h-16 border-b border-white/10 flex-shrink-0">
          <div className="w-9 h-9 bg-gradient-to-br from-violet-400 to-indigo-500 rounded-xl flex items-center justify-center shadow-lg shadow-violet-500/25 flex-shrink-0">
            <Zap className="w-4 h-4 text-white" />
          </div>
          <p className="text-sm font-semibold text-white leading-tight">Q-Agent Eval</p>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto scrollbar-hide">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/chat'}
              className={({ isActive }) =>
                `sidebar-nav-link${isActive ? ' active' : ''}`
              }
            >
              <item.icon className="w-4 h-4 flex-shrink-0" />
              {item.label}
            </NavLink>
          ))}
        </nav>

        {/* Gear icon at bottom — disabled during active run */}
        <div className="px-3 py-3 border-t border-white/10 flex-shrink-0">
          <button
            onClick={toggle}
            disabled={isRunActive}
            className={`sidebar-nav-link w-full ${isRunActive ? 'opacity-40 cursor-not-allowed' : ''}`}
          >
            <Settings2 className="w-4 h-4 flex-shrink-0" />
            Settings
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="ml-48 xl:ml-60 flex-1 min-w-0">
        <Outlet />
      </main>
    </div>
  );
}
