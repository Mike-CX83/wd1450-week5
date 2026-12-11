export interface Sample { id: number; name: string; description: string }
export async function readJson<T>(path: string): Promise<T> {
  const response = await fetch('/api/' + path, {cache:'no-store'});
  if (!response.ok) throw new Error('HTTP ' + response.status);
  return response.json() as Promise<T>;
}
