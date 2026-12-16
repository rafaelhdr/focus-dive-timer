import { Component, type ReactNode } from "react";
import { ChunkLoadError } from "@/utils/chunkReload";

interface Props {
  children: ReactNode;
  /** Changing this (e.g. the pathname) clears the error. */
  resetKey: string;
}

interface State {
  error: Error | null;
}

/**
 * Catches lazy-route chunk failures only, so the timer effects mounted above
 * the router keep running. Every other error goes on to <SentryErrorBoundary>.
 */
class ChunkErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidUpdate(prev: Props) {
    if (this.state.error && prev.resetKey !== this.props.resetKey) {
      this.setState({ error: null });
    }
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    if (!(error instanceof ChunkLoadError)) throw error;
    return (
      <div role="alert" className="mx-auto my-16 max-w-md p-6 text-center">
        <p className="mb-4">A new version of Focus Dive is available.</p>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="rounded bg-primary px-4 py-2 font-medium text-primary-foreground"
        >
          Reload
        </button>
      </div>
    );
  }
}

export default ChunkErrorBoundary;
