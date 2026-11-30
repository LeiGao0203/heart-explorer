import { defineConfig } from 'vite';
export default defineConfig({build:{target:'es2022',rollupOptions:{input:{atlas:'index.html'},output:{manualChunks:{three:['three','three/addons/loaders/GLTFLoader.js','three/addons/controls/OrbitControls.js','three/addons/environments/RoomEnvironment.js']}}}}});
