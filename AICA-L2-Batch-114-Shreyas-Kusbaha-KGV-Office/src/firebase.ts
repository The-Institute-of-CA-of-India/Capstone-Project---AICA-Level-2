/// <reference types="vite/client" />
import { initializeApp } from "firebase/app";
import { getAuth, connectAuthEmulator, setPersistence, browserSessionPersistence, browserLocalPersistence } from "firebase/auth";
export const cloudBuild:boolean=false;
const config={
 apiKey:"demo-key",authDomain:"demo-kgv-office.firebaseapp.com",
 projectId:"demo-kgv-office",appId:"1:123456789:web:kgv-office-demo"
};
const app=initializeApp(config);
export const auth=getAuth(app);
connectAuthEmulator(auth,"http://127.0.0.1:9099");
export const setLoginPersistence=(remember:boolean)=>setPersistence(auth,remember?browserLocalPersistence:browserSessionPersistence);
export const db={};
