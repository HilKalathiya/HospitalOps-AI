import { Component, ErrorInfo, ReactNode } from 'react'

interface Props {
  children: ReactNode
}

interface State {
  hasError: boolean
  error: Error | null
}

export class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    error: null,
  }

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error }
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('ErrorBoundary caught an error:', error, errorInfo)
  }

  private handleReset = () => {
    this.setState({ hasError: false, error: null })
    window.location.href = '/'
  }

  public render() {
    if (this.state.hasError) {
      return (
        <div className="grid min-h-screen place-items-center p-6">
          <div className="card card-pad max-w-md text-center">
            <div className="mx-auto grid h-10 w-10 place-items-center rounded-xl border border-risk-critical/30 bg-risk-critical/10 font-semibold text-risk-critical">!</div>
            <h2 className="mt-4 text-[17px] font-semibold">Something broke on this page</h2>
            <p className="mt-1 text-[13.5px] text-fg-3">{this.state.error?.message || 'An unexpected rendering error occurred.'}</p>
            <button onClick={this.handleReset} className="mt-5 h-10 rounded-lg bg-brand px-4 text-sm font-medium text-canvas">
              Back to the dashboard
            </button>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}
