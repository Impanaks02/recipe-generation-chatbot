type Props = { missing: string[]; optional: string[] }
export default function MissingIngredients({ missing, optional }: Props) {
  return <div className="recipe-missing"><span><b>Still needed:</b> {missing.length ? missing.join(', ') : 'nothing'}</span>{optional.length > 0 && <small>Optional: {optional.join(', ')}</small>}</div>
}
