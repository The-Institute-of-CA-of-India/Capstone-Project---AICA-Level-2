import assert from "node:assert/strict";

import {
  initializeApp as initializeAdmin,
  deleteApp as deleteAdmin
} from "firebase-admin/app";

import { getAuth as getAdminAuth } from "firebase-admin/auth";
import { getFirestore as getAdminFirestore } from "firebase-admin/firestore";

if (
  process.env.FIREBASE_AUTH_EMULATOR_HOST !== "127.0.0.1:9099" ||
  process.env.FIRESTORE_EMULATOR_HOST !== "127.0.0.1:8080"
) {
  throw new Error("Safety check failed: local emulators required.");
}

const projectId = "demo-kgv-office";
const admin = initializeAdmin({ projectId });
const adminAuth = getAdminAuth(admin);
const adminDb = getAdminFirestore(admin);

const users = [
  {
    uid: "demo-director",
    email: "director@kgv.test",
    password: "DemoDirector123!",
    name: "Demo Director",
    role: "director"
  },
  {
    uid: "demo-employee",
    email: "employee@kgv.test",
    password: "DemoEmployee123!",
    name: "Demo Employee",
    role: "employee"
  },
  { uid: "demo-director-2", email: "director2@kgv.test", password: "DemoDirector234!", name: "Demo Director 2", role: "director" },
  { uid: "demo-employee-2", email: "employee2@kgv.test", password: "DemoEmployee234!", name: "Demo Employee 2", role: "employee" }
];

for (const user of users) {
  try {
    await adminAuth.getUser(user.uid);
    await adminAuth.updateUser(user.uid, {
      email: user.email,
      password: user.password
    });
  } catch (error) {
    if (error.code !== "auth/user-not-found") throw error;

    await adminAuth.createUser({
      uid: user.uid,
      email: user.email,
      password: user.password
    });
  }

  await adminDb.collection("users").doc(user.uid).set({
    name: user.name,
    role: user.role
  });
}


const linkedEmployee = adminDb
  .collection("employees")
  .doc("demo-linked-employee");

if (!(await linkedEmployee.get()).exists) {
  await linkedEmployee.set({
    name: "Demo Employee - Linked Login",
    designation: "Test Executive",
    department: "Accounts",
    email: users[1].email,
    phone: "",
    joiningDate: "",
    status: "Active",
    accountUid: users[1].uid,
    createdAt: new Date(),
    createdBy: users[0].uid,
    updatedAt: new Date(),
    updatedBy: users[0].uid
  });
} else {
  await linkedEmployee.update({
    status: "Active",
    accountUid: users[1].uid
  });
}

await adminDb.collection("users").doc(users[1].uid).update({
  employeeId: "demo-linked-employee"
});

const linked2 = adminDb.collection("employees").doc("demo-linked-employee-2");
if (!(await linked2.get()).exists) {
  await linked2.set({name:"Demo Employee 2 - Linked Login",designation:"Test Executive",department:"Accounts",email:users[3].email,phone:"",joiningDate:"",status:"Active",accountUid:users[3].uid,createdAt:new Date(),createdBy:users[0].uid,updatedAt:new Date(),updatedBy:users[0].uid});
} else { await linked2.update({status:"Active",accountUid:users[3].uid}); }
await adminDb.collection("users").doc(users[3].uid).update({employeeId:"demo-linked-employee-2"});


await deleteAdmin(admin);
console.log("Synthetic candidate accounts seeded.");
