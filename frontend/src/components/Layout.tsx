import { Outlet, Link, useLocation } from 'react-router-dom'
import { Brain, LayoutDashboard, PlusCircle, Search, Cpu } from 'lucide-react'
import clsx from 'clsx'

const navItems = [
  { path: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { path: '/new', icon: PlusCircle, label: 'New Run' },
  { path: '/knowledge', icon: Search, label: 'Knowledge' },
  { path: '/modes', icon: Cpu, label: 'Modes' },
]

export default function Layout() {
  const location = useLocation()

  return (
    <div className="min-h-screen bg-cognitive-950">
      {/* Sidebar */}
      <aside className="fixed left-0 top-0 h-screen w-64 bg-cognitive-900/80 backdrop-blur-xl border-r border-cognitive-800 flex flex-col">
        {/* Logo */}
        <div className="p-6 border-b border-cognitive-800">
          <Link to="/" className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-accent-400 to-accent-600 flex items-center justify-center">
              <Brain className="w-6 h-6 text-white" />
            </div>
            <div>
              <h1 className="font-display font-bold text-lg text-white">Cognitive OS</h1>
              <p className="text-xs text-cognitive-400">12 Modes • 5 Stages</p>
            </div>
          </Link>
        </div>

        {/* Navigation */}
        <nav className="flex-1 p-4">
          <ul className="space-y-2">
            {navItems.map((item) => {
              const isActive = location.pathname === item.path
              return (
                <li key={item.path}>
                  <Link
                    to={item.path}
                    className={clsx(
                      'flex items-center gap-3 px-4 py-3 rounded-lg transition-all duration-200',
                      isActive
                        ? 'bg-accent-500/20 text-accent-300 border border-accent-500/30'
                        : 'text-cognitive-300 hover:bg-cognitive-800 hover:text-white'
                    )}
                  >
                    <item.icon className="w-5 h-5" />
                    <span className="font-medium">{item.label}</span>
                  </Link>
                </li>
              )
            })}
          </ul>
        </nav>

        {/* Footer */}
        <div className="p-4 border-t border-cognitive-800">
          <div className="bg-cognitive-800/50 rounded-lg p-3">
            <div className="flex items-center gap-2 text-sm text-cognitive-400">
              <div className="w-2 h-2 rounded-full bg-green-400 animate-pulse" />
              <span>System Online</span>
            </div>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <main className="ml-64 min-h-screen">
        <div className="p-8">
          <Outlet />
        </div>
      </main>

      {/* Background gradient */}
      <div className="fixed inset-0 -z-10 overflow-hidden pointer-events-none">
        <div className="absolute -top-1/2 -right-1/2 w-full h-full bg-gradient-to-bl from-accent-500/5 to-transparent rounded-full blur-3xl" />
        <div className="absolute -bottom-1/2 -left-1/2 w-full h-full bg-gradient-to-tr from-accent-600/5 to-transparent rounded-full blur-3xl" />
      </div>
    </div>
  )
}



