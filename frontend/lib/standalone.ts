interface IosNavigator extends Navigator {
  standalone?: boolean;
}

/**
 * True only for an iOS home-screen web app. `navigator.standalone` exists on
 * iOS Safari alone, which is the point: Android Chrome already ships its own
 * pull-to-refresh for installed apps, so iOS-only behavior must not run there.
 */
export function isIosStandalone(): boolean {
  return (navigator as IosNavigator).standalone === true;
}
