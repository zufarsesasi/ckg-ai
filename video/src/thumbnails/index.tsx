import { Still } from "remotion";
import { Thumbnail, THUMBS, TH, TW } from "./Thumbnail";

/** Thumbnail YouTube 1280×720, satu <Still> per episode. Render: `remotion still src/thumbnail-index.ts <id> …`. */
export const Thumbnails: React.FC = () => (
  <>
    {THUMBS.map((t) => (
      <Still key={t.id} id={t.id} component={Thumbnail} width={TW} height={TH} defaultProps={{ id: t.id }} />
    ))}
  </>
);
