// A listener's room token for the deck, fetched from the stage server on the server side
// (a browser on another address is not allowed to ask it directly). No secret lives here.
module.exports = async (req, res) => {
  const pin = req.query && req.query.pin ? `&pin=${encodeURIComponent(String(req.query.pin))}` : "";
  res.setHeader("Cache-Control", "no-store");
  try {
    const answer = await fetch(`https://mayday-stage.vercel.app/api/token?role=stage${pin}`, { cache: "no-store" });
    res.setHeader("Content-Type", "application/json");
    res.status(answer.status).send(await answer.text());
  } catch (e) {
    res.status(502).json({ error: "The stage server did not answer" });
  }
};
