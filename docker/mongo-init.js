// Runs once, when the volume is empty. The API gets a user limited to its own database.
db.getSiblingDB(process.env.MONGODB_DATABASE).createUser({
  user: "api",
  pwd: process.env.MONGO_API_PASSWORD,
  roles: ["readWrite"],
});
