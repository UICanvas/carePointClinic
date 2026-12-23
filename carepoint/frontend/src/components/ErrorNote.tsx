export function ErrorNote({ message }: { message: string | null }) {
  return message ? <p role="alert" className="error">{message}</p> : null;
}
