import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('#src/services/cleeng.account.service', () => ({
  canUpdateEmail: true,
  canChangePasswordWithOldPassword: true,
  updateCustomer: vi.fn(),
  login: vi.fn(),
  getCustomerConsents: vi.fn(),
  getPublisherConsents: vi.fn(),
}));

vi.mock('#src/services/inplayer.account.service', () => ({
  canUpdateEmail: false,
  canChangePasswordWithOldPassword: false,
}));

vi.mock('#src/stores/FavoritesController', () => ({
  restoreFavorites: vi.fn(async () => undefined),
  serializeFavorites: vi.fn(),
}));

vi.mock('#src/stores/WatchHistoryController', () => ({
  restoreWatchHistory: vi.fn(async () => undefined),
  serializeWatchHistory: vi.fn(),
}));

vi.mock('#src/providers/QueryProvider', () => ({
  queryClient: {
    invalidateQueries: vi.fn(async () => undefined),
  },
}));

import * as cleengAccountService from '#src/services/cleeng.account.service';
import { useAccountStore } from '#src/stores/AccountStore';
import { useConfigStore } from '#src/stores/ConfigStore';
import { login, updateUser } from './AccountController';

const auth = {
  jwt: 'header.payload.signature',
  refreshToken: 'refresh-token',
};
const user = {
  id: 42,
  email: 'viewer@example.test',
  firstName: 'Before',
  lastName: 'Viewer',
};

describe('AccountController public account behavior', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    const currentConfig = useConfigStore.getState().config;
    useConfigStore.setState({
      accessModel: 'AVOD',
      config: {
        ...currentConfig,
        integrations: {
          ...currentConfig.integrations,
          cleeng: {
            id: 'publisher-id',
            useSandbox: true,
          },
          inplayer: {
            clientId: null,
            assetId: null,
            useSandbox: true,
          },
        },
      },
    });
    useAccountStore.setState({
      loading: false,
      auth,
      user,
      customerConsents: null,
      publisherConsents: null,
      canUpdateEmail: true,
    });
  });

  it('updates the stored customer after a successful profile update', async () => {
    const updatedUser = {
      ...user,
      firstName: 'After',
      lastName: 'Update',
    };
    vi.mocked(cleengAccountService.updateCustomer).mockResolvedValue({
      errors: [],
      responseData: updatedUser,
    } as never);

    await updateUser({ firstName: 'After', lastName: 'Update' });

    expect(cleengAccountService.updateCustomer).toHaveBeenCalledWith(
      {
        firstName: 'After',
        lastName: 'Update',
        id: '42',
      },
      true,
      auth.jwt,
    );
    expect(useAccountStore.getState().user).toEqual(updatedUser);
  });

  it('stores account and consent data returned by a successful login', async () => {
    const customerConsents = [{ name: 'marketing', value: true }];
    const publisherConsents = [{ name: 'terms', required: true }];
    vi.mocked(cleengAccountService.login).mockResolvedValue({
      auth,
      user,
      customerConsents,
    } as never);
    vi.mocked(cleengAccountService.getCustomerConsents).mockResolvedValue({
      responseData: { consents: customerConsents },
      consents: customerConsents,
    } as never);
    vi.mocked(cleengAccountService.getPublisherConsents).mockResolvedValue({
      responseData: { consents: publisherConsents },
      consents: publisherConsents,
    } as never);

    await login('viewer@example.test', 'password');

    expect(cleengAccountService.login).toHaveBeenCalledWith({
      config: useConfigStore.getState().config,
      email: 'viewer@example.test',
      password: 'password',
    });
    expect(useAccountStore.getState()).toEqual(
      expect.objectContaining({
        loading: false,
        auth,
        user,
        customerConsents,
        publisherConsents,
      }),
    );
  });
});
