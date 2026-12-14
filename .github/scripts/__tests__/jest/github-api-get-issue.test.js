// __tests__/jest/github-api-get-issue.test.js
//
// Run from .github/scripts:
// npm run test:js -- github-api-get-issue.test.js

const { getIssue } = require('../../shared/api/github-api');

describe('getIssue', () => {
  test('requests the issue by number and returns the response data', async () => {
    const issue = {
      number: 42,
      state: 'open',
      labels: [{ name: 'skill: beginner' }],
      assignees: [],
    };
    const get = jest.fn(async () => ({ data: issue }));
    const github = { rest: { issues: { get } } };

    const result = await getIssue({
      github,
      owner: 'hiero-ledger',
      repo: 'hiero-sdk-python',
      issueNumber: 42,
    });

    expect(get).toHaveBeenCalledTimes(1);
    expect(get).toHaveBeenCalledWith({
      owner: 'hiero-ledger',
      repo: 'hiero-sdk-python',
      issue_number: 42,
    });
    expect(result).toBe(issue);
  });

  test('propagates API errors to the caller', async () => {
    const get = jest.fn(async () => {
      throw new Error('Not Found');
    });
    const github = { rest: { issues: { get } } };

    await expect(
      getIssue({
        github,
        owner: 'hiero-ledger',
        repo: 'hiero-sdk-python',
        issueNumber: 7,
      })
    ).rejects.toThrow('Not Found');
  });
});
