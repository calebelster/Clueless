// board view, 3x3 rooms + hallways + tokens, click a tile to move
// legal move highlighting is a hint only, the server rejects illegal moves

const ROOMS = [
  { id: "study", name: "Study", row: 1, col: 1, passage: "Kitchen" },
  { id: "hall", name: "Hall", row: 1, col: 3 },
  { id: "lounge", name: "Lounge", row: 1, col: 5, passage: "Conservatory" },
  { id: "library", name: "Library", row: 3, col: 1 },
  { id: "billiard room", name: "Billiard Room", row: 3, col: 3 },
  { id: "dining room", name: "Dining Room", row: 3, col: 5 },
  { id: "conservatory", name: "Conservatory", row: 5, col: 1, passage: "Lounge" },
  { id: "ballroom", name: "Ballroom", row: 5, col: 3 },
  { id: "kitchen", name: "Kitchen", row: 5, col: 5, passage: "Study" },
];

// hallways between rooms, rows and cols on a 5x5 grid
const HALLWAYS = [
  { id: "study-hall", row: 1, col: 2 },
  { id: "hall-lounge", row: 1, col: 4 },
  { id: "study-library", row: 2, col: 1 },
  { id: "hall-billiard_room", row: 2, col: 3 },
  { id: "lounge-dining_room", row: 2, col: 5 },
  { id: "library-billiard_room", row: 3, col: 2 },
  { id: "billiard_room-dining_room", row: 3, col: 4 },
  { id: "library-conservatory", row: 4, col: 1 },
  { id: "billiard_room-ballroom", row: 4, col: 3 },
  { id: "dining_room-kitchen", row: 4, col: 5 },
  { id: "conservatory-ballroom", row: 5, col: 2 },
  { id: "ballroom-kitchen", row: 5, col: 4 },
];

// adjacent locations + secret passages
const NEIGHBORS = {
  study: ["study-hall", "study-library", "kitchen"],
  hall: ["study-hall", "hall-billiard_room", "hall-lounge"],
  lounge: ["hall-lounge", "lounge-dining_room", "conservatory"],
  library: ["study-library", "library-billiard_room", "library-conservatory"],
  "billiard room": [
    "hall-billiard_room",
    "library-billiard_room",
    "billiard_room-dining_room",
    "billiard_room-ballroom",
  ],
  "dining room": ["lounge-dining_room", "billiard_room-dining_room", "dining_room-kitchen"],
  conservatory: ["library-conservatory", "conservatory-ballroom", "lounge"],
  ballroom: ["billiard_room-ballroom", "conservatory-ballroom", "ballroom-kitchen"],
  kitchen: ["ballroom-kitchen", "dining_room-kitchen", "study"],
  "study-hall": ["study", "hall"],
  "hall-lounge": ["hall", "lounge"],
  "study-library": ["study", "library"],
  "hall-billiard_room": ["hall", "billiard room"],
  "lounge-dining_room": ["lounge", "dining room"],
  "library-billiard_room": ["library", "billiard room"],
  "billiard_room-dining_room": ["billiard room", "dining room"],
  "library-conservatory": ["library", "conservatory"],
  "billiard_room-ballroom": ["billiard room", "ballroom"],
  "dining_room-kitchen": ["dining room", "kitchen"],
  "conservatory-ballroom": ["conservatory", "ballroom"],
  "ballroom-kitchen": ["ballroom", "kitchen"],
};

// one color per suspect
const TOKEN_COLORS = {
  "miss scarlet": "#b03a2e",
  "colonel mustard": "#b7770d",
  "mrs. white": "#616e6c",
  "mr. green": "#1e7e34",
  "mrs. peacock": "#21618c",
  "professor plum": "#6c3483",
};

function initials(character) {
  return character
    .split(" ")
    .map((word) => word[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

export function Board({ boardLocations, myCharacter, canAct, highlight, onMove }) {
  // group tokens by location
  const tokensByLocation = {};
  for (const [character, location] of Object.entries(boardLocations ?? {})) {
    (tokensByLocation[location] ??= []).push(character);
  }

  const myLocation = myCharacter ? boardLocations?.[myCharacter] : null;
  const legalMoves = highlight && myLocation ? NEIGHBORS[myLocation] ?? [] : [];

  function handleTileClick(tile) {
    if (!canAct) {
      return;
    }
    onMove(tile.id);
  }

  function renderTile(tile, kind) {
    const isLegal = legalMoves.includes(tile.id);
    const tokens = tokensByLocation[tile.id] ?? [];
    return (
      <button
        key={tile.id}
        className={`tile ${kind}${isLegal ? " legal" : ""}`}
        style={{ gridRow: tile.row, gridColumn: tile.col }}
        onClick={() => handleTileClick(tile)}
        disabled={!canAct}
        title={tile.name}
      >
        {kind === "room" && <span className="tile-name">{tile.name}</span>}
        {tile.passage && (
          <span className="passage" title={`Secret passage to ${tile.passage}`}>
            ⇄
          </span>
        )}
        <span className="tokens">
          {tokens.map((character) => (
            <span
              key={character}
              className={`token${character === myCharacter ? " mine" : ""}`}
              style={{ background: TOKEN_COLORS[character] ?? "#5d6d7e" }}
            >
              {initials(character)}
            </span>
          ))}
        </span>
      </button>
    );
  }

  return (
    <section className="panel board-panel">
      <div className="board">
        {ROOMS.map((room) => renderTile(room, "room"))}
        {HALLWAYS.map((hallway) => renderTile(hallway, "hallway"))}
      </div>
      <p className="hint">
        Click a highlighted tile to move there. The server rejects illegal moves.
      </p>
    </section>
  );
}
