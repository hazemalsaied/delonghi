/**
 * Les deux adresses de la vitrine (UI-10).
 *
 * Vides tant qu'elles ne sont pas fournies : l'accueil **masque** alors le lien, au lieu
 * d'en offrir un mort. Un lien de vitrine qui ne mène nulle part est pire que son
 * absence — c'est la page qu'un employeur ouvre en premier.
 *
 * Elles vivent ici, en clair dans le dépôt, et non dans une variable d'environnement :
 * ce sont deux adresses publiques, et les versionner les rend relisibles et modifiables
 * sans reconfigurer un déploiement. Ce module ne lit rien et n'appelle rien.
 */

export const REPO_URL = "";
/** TODO(humain) : l'URL du dépôt GitHub du projet. */

export const CV_URL = "";
/** TODO(humain) : l'URL du CV vers lequel la vitrine renvoie. */
