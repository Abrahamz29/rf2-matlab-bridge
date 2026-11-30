/** Select the original final case of every grid cell or one diagnostic case. */
export function acceptsTest(input, packet) {
  if (!Number.isInteger(packet.test_id) || packet.test_id < 0) return false;
  if (input.expected_test_id === undefined) return packet.test_id % 5 === 4;
  return Number.isInteger(input.expected_test_id) &&
    input.expected_test_id >= 0 &&
    (input.expected_test_id < 5 || input.expected_test_id % 5 === 4) &&
    packet.test_id === input.expected_test_id;
}
