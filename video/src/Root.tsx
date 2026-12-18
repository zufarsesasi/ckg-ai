import { Composition } from "remotion";
import { Ep0, ep0 } from "./episodes/ep0";
import { Ep1, ep1 } from "./episodes/ep1";
import { Ep2, ep2 } from "./episodes/ep2";
import { Ep3, ep3 } from "./episodes/ep3";
import { Ep4, ep4 } from "./episodes/ep4";
import { FPS, H, W } from "./theme";

// id komposisi = id episode (dipakai record/render.mjs: npm run render -- ep0).
export const Root: React.FC = () => (
  <>
    <Composition id="ep0" component={Ep0} durationInFrames={ep0.total} fps={FPS} width={W} height={H} />
    <Composition id="ep1" component={Ep1} durationInFrames={ep1.total} fps={FPS} width={W} height={H} />
    <Composition id="ep2" component={Ep2} durationInFrames={ep2.total} fps={FPS} width={W} height={H} />
    <Composition id="ep3" component={Ep3} durationInFrames={ep3.total} fps={FPS} width={W} height={H} />
    <Composition id="ep4" component={Ep4} durationInFrames={ep4.total} fps={FPS} width={W} height={H} />
  </>
);
