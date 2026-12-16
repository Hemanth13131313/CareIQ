import { Component, ErrorInfo, ReactNode } from 'react'

interface Props {
  children: ReactNode
}

interface State {
  hasError: boolean
  message: string
}

export class ErrorBoundary extends Component<Props, State> {
  public state: State = { hasError: false, message: '' }

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message }
  }

  public componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('CareIQ UI error boundary caught:', error, info)
  }

  public render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="mx-auto my-12 max-w-xl rounded-xl border border-rose-200 bg-white p-6 shadow-sm"
        >
          <h1 className="text-lg font-semibold text-rose-900">
            Something went wrong in this screen
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            {this.state.message || 'An unexpected rendering error occurred.'}
          </p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800"
          >
            Reload CareIQ
          </button>
        </div>
      )
    }
    return this.props.children
  }
}
