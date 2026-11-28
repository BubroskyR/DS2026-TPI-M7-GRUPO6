// La pasarela de pago es simulada, igual que en M7 (app/services/pasarela.py).
//
// En una aplicación real, la persona escribe el número de la tarjeta en el
// formulario de la pasarela (Mercado Pago, por ejemplo), y la pasarela le
// devuelve a la pantalla un token que representa esa tarjeta. La pantalla le
// manda a M7 solo ese token y los últimos 4 dígitos: el número completo nunca
// pasa por M7 (RNF-19). Acá el token se inventa, porque no hay pasarela.
export function tokenizar(tipo) {
  return `simulado-${tipo}-${crypto.randomUUID()}`;
}
