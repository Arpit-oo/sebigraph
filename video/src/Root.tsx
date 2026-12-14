import { Composition } from 'remotion';
import { Launch, DURATION } from './Launch';

export const Root = () => (
  <Composition id="Launch" component={Launch} durationInFrames={DURATION} fps={30} width={1920} height={1080} />
);
