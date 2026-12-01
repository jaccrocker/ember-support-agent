import React from 'react';
import {Composition, registerRoot} from 'remotion';
import {EmberDemo} from './video';

registerRoot(() => <Composition id="EmberDemo" component={EmberDemo} durationInFrames={5400} fps={30} width={1920} height={1080}/>);
