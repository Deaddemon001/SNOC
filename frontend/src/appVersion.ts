import { version } from '../package.json'

const servedVersion = (window as Window & { __APP_VERSION__?: string }).__APP_VERSION__

export const appVersion = servedVersion && servedVersion !== '__APP_VERSION__' ? servedVersion : version
